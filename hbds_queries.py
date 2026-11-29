"""Typed instance queries over an immutable HBDS database snapshot."""
from __future__ import annotations
import base64
import copy
from decimal import Decimal, InvalidOperation, localcontext
import json
import math
from hbds_database import DatabaseError, classification

PROFILE = 'hbds-json-instance-v1'
SIGNATURES = {
    'OBJ': ('class','object'), 'OBJOF': ('object','class'),
    'EFF': ('definition','objectLink'), 'EFFOF': ('objectLink','definition'),
    'OPSC': ('object','objectLink'), 'ONSC': ('object','objectLink'),
    'OINI': ('objectLink','object'), 'OFIN': ('objectLink','object'),
    'OPSCR': ('object','objectLink'), 'ONSCR': ('object','objectLink'),
    'OPSCC': ('object','objectLink'), 'ONSCC': ('object','objectLink'),
    'OPSCRC': ('object','objectLink'), 'ONSCRC': ('object','objectLink'),
    'OATT': ('object','objectAttribute'), 'OATTOF': ('objectAttribute','object'),
    'VATTOF': ('objectAttribute','classAttribute'), 'VAL': ('objectAttribute','values'),
    'VATT': ('classAttribute','objectAttribute'), 'OATTN': ('object','objectAttribute'),
    'CARD': ('*','scalar'), 'SIGMA': ('values','scalar'),
}


def _virtual(prefix, *parts):
    return prefix+base64.urlsafe_b64encode(json.dumps(parts,ensure_ascii=False,separators=(',',':')).encode()).decode().rstrip('=')


def _parts(prefix, identity):
    try:
        if not isinstance(identity,str) or not identity.startswith(prefix): raise ValueError('Invalid prefix')
        value=identity[len(prefix):]
        parts=json.loads(base64.urlsafe_b64decode(value+'='*(-len(value)%4)))
        if not isinstance(parts,list) or len(parts)!=2 or any(not isinstance(p,str) or not p for p in parts):
            raise ValueError('Expected two identity strings')
        if _virtual(prefix,*parts)!=identity: raise ValueError('Non-canonical reference')
        return parts
    except Exception as exc:
        raise DatabaseError('invalid_reference',identity) from exc


def _ref(kind,identity,**extra):
    return dict(type=kind,id=identity,**extra)


def _typed_equal(left, right):
    if isinstance(left,bool) or isinstance(right,bool):
        return type(left) is type(right) and left == right
    if isinstance(left,(int,float)) and isinstance(right,(int,float)): return left == right
    if type(left) is not type(right): return False
    if isinstance(left,list): return len(left)==len(right) and all(_typed_equal(a,b) for a,b in zip(left,right))
    if isinstance(left,dict): return left.keys()==right.keys() and all(_typed_equal(left[k],right[k]) for k in left)
    return left == right


def _ordered_domain(value):
    if isinstance(value,str):return 'text'
    if type(value) in (int,float) and (type(value) is int or math.isfinite(value)):return 'number'
    return None


def _in_range(value,bounds):
    domain=_ordered_domain(next(iter(bounds.values())))
    return _ordered_domain(value)==domain and ('min' not in bounds or value>=bounds['min']) and ('max' not in bounds or value<=bounds['max'])


def _unique(items):
    values={(x['type'],x['id'],x.get('direction','forward')):x for x in items}
    return [values[k] for k in sorted(values)]


def _limit(request,key,default):
    limit=request.get(key,default)
    if not isinstance(limit,int) or isinstance(limit,bool) or not 1<=limit<=100000:
        raise DatabaseError('invalid_result_limit' if key=='maxResults' else 'invalid_path_limit',f'{key} must be 1..100000',422)
    return limit


class _Results(list):
    """Bound unique intermediate results while they are produced, not afterward."""
    def __init__(self,limit):
        super().__init__();self.limit=limit;self.seen=set()

    def append(self,item):
        key=(item['type'],item['id'],item.get('direction','forward')) if 'type' in item else ('values',item['source']['id'])
        if key in self.seen: return
        if len(self)>=self.limit: raise DatabaseError('evaluation_limit','Complete result exceeds maxResults',422)
        self.seen.add(key);super().append(item)

    def extend(self,items):
        for item in items:self.append(item)


def _sum_values(items):
    numbers=[]
    for item in items:
        if item['state']!='known': raise DatabaseError('missing_value','SIGMA requires known values',422)
        value=item['value']
        if isinstance(value,bool) or not isinstance(value,(int,float)):
            raise DatabaseError('unsupported_numeric_domain','SIGMA supports finite JSON integer/decimal values',501)
        try:number=Decimal(str(value))
        except InvalidOperation as exc:raise DatabaseError('invalid_number',str(value),422) from exc
        if not number.is_finite():raise DatabaseError('invalid_number','SIGMA requires finite numbers',422)
        numbers.append(number)
    if not numbers:return '0'
    # Cover the full exponent span plus carries from adding every operand.
    # Default Decimal precision (28) silently drops small known addends.
    low=min(n.as_tuple().exponent for n in numbers)
    high=max(n.adjusted() for n in numbers)
    with localcontext() as context:
        context.prec=max(1,high-low+1)+len(str(len(numbers)))+1
        return str(sum(numbers,Decimal(0)))


class QueryIndex:
    def __init__(self,snapshot):
        self.snapshot=snapshot
        self.scope=snapshot.get('manifest',{}).get('structureId')
        g=snapshot['model']['hypergraph']
        self.nodes={n['id']:n for n in g['class']}
        self.objects={o['id']:o for o in g['object']}
        self.links={l['id']:l for l in g['link']}
        self.edges={e['id']:e for e in g['objectLink']}
        self.closure=classification(snapshot['model'],snapshot.get('typedGraph'))
        self.attributes={a['id']:(n,a) for n in g['class'] for a in n.get('attributes',[])}
        self.effective={c:{a['id'] for p in owners for a in self.nodes[p].get('attributes',[])} for c,owners in self.closure.items()}
        self.outgoing={o:[] for o in self.objects};self.incoming={o:[] for o in self.objects}
        for edge in self.edges.values():
            self.outgoing[edge['sourceObjectId']].append(edge)
            self.incoming[edge['targetObjectId']].append(edge)
        self.concepts={}
        for a in snapshot.get('typedGraph',{}).get('associations',[]):
            if a.get('role')=='conceptMapping' and a.get('source',{}).get('type')=='relation':
                self.concepts.setdefault(a['source']['id'],set()).add(a['target']['id'])

    def link_type(self,identity):
        link=self.links[identity]
        a=self.nodes[link['sourceClassId']].get('type')=='hyperclass'
        b=self.nodes[link['targetClassId']].get('type')=='hyperclass'
        return 'hyperlink' if a and b else 'mixedLink' if a or b else 'classLink'

    def verify(self,item):
        if not isinstance(item,dict):raise DatabaseError('invalid_reference','Typed reference required',422)
        if item.get('structureId',self.scope)!=self.scope:
            raise DatabaseError('cross_structure_reference',str(item),422)
        kind,identity=item.get('type'),item.get('id')
        if not isinstance(kind,str) or not isinstance(identity,str) or not identity:
            raise DatabaseError('invalid_reference',str(item),422)
        valid=False
        if kind in ('class','hyperclass'):
            valid=identity in self.nodes and (self.nodes[identity].get('type')=='hyperclass')==(kind=='hyperclass')
        elif kind in ('classLink','hyperlink','mixedLink'):
            valid=identity in self.links and self.link_type(identity)==kind
        elif kind=='object': valid=identity in self.objects
        elif kind=='objectLink': valid=identity in self.edges
        elif kind=='objectAttribute':
            if isinstance(identity,str) and identity.startswith('oa:'):
                obj,attr=_parts('oa:',identity)
                valid=obj in self.objects and attr in self.effective[self.objects[obj]['classId']]
                if item.get('objectId',obj)!=obj or item.get('attributeId',attr)!=attr:
                    raise DatabaseError('invalid_reference','Object attribute fields disagree with identity',422)
        elif kind in ('classAttribute','hyperattribute'):
            if isinstance(identity,str) and identity.startswith('ca:'):
                cls,attr=_parts('ca:',identity)
                valid=kind=='classAttribute' and cls in self.nodes and self.nodes[cls].get('type')!='hyperclass' and attr in self.effective[cls]
                if item.get('effectiveClassId',cls)!=cls:
                    raise DatabaseError('invalid_reference','Effective class disagrees with identity',422)
            elif identity in self.attributes:
                node,_=self.attributes[identity]
                valid=(node.get('type')=='hyperclass')==(kind=='hyperattribute')
        if not valid:
            raise DatabaseError('unknown_or_wrong_type',str(item),422)
        if item.get('direction','forward') not in ('forward','reverse'):
            raise DatabaseError('invalid_direction',str(item),422)
        if 'direction' in item and kind not in ('classLink','hyperlink','mixedLink','objectLink'):
            raise DatabaseError('invalid_direction','Direction applies only to link views',422)

    def oa(self,obj,attr):
        return _ref('objectAttribute',_virtual('oa:',obj,attr),objectId=obj,attributeId=attr)

    def relation_ids(self,params):
        if 'classLinkId' in params and 'relation' in params:
            raise DatabaseError('ambiguous_relation','Choose relation concept or classLinkId, not both',422)
        if params.get('classLinkId'):
            identity=params['classLinkId']
            if not isinstance(identity,str) or identity not in self.links: raise DatabaseError('unknown_relation_definition',str(identity),422)
            return {identity}
        relation=params.get('relation')
        if isinstance(relation,dict):
            if relation.get('type')!='relation' or relation.get('structureId',self.scope)!=self.scope:
                raise DatabaseError('invalid_relation_reference',str(relation),422)
            relation=relation.get('id')
        if not isinstance(relation,str) or relation not in self.concepts:
            raise DatabaseError('unknown_relation_concept','Use a registered relation concept or explicit classLinkId shortcut',422)
        if self.concepts[relation]-self.links.keys():
            raise DatabaseError('unsupported_relation_mapping','This execution profile requires realized relationship definitions',501)
        return self.concepts[relation]

    def validate_params(self,name,params):
        allowed=set()
        if name in ('OPSCR','ONSCR','OPSCRC','ONSCRC'):allowed.update(('relation','classLinkId'));self.relation_ids(params)
        if name in ('OPSCC','ONSCC','OPSCRC','ONSCRC'):
            allowed.add('classId');cls=params.get('classId')
            if not isinstance(cls,str) or cls not in self.nodes or self.nodes[cls].get('type')=='hyperclass':
                raise DatabaseError('invalid_class_restriction',str(cls),422)
        if name=='OATTN':
            allowed.update(('name','equals','range'))
            if not isinstance(params.get('name'),str) or not params['name'].strip():
                raise DatabaseError('invalid_attribute_name','OATTN requires a nonblank name',422)
            if 'equals' in params:
                try: json.dumps(params['equals'],allow_nan=False)
                except (ValueError,TypeError): raise DatabaseError('invalid_filter_value','equals requires a finite JSON value',422)
            if 'range' in params:
                bounds=params['range']
                if 'equals' in params or not isinstance(bounds,dict) or not bounds or set(bounds)-{'min','max'}:
                    raise DatabaseError('invalid_attribute_range','Use equals or a nonempty inclusive min/max range',422)
                domains={_ordered_domain(v) for v in bounds.values()}
                if None in domains or len(domains)!=1 or ('min' in bounds and 'max' in bounds and bounds['min']>bounds['max']):
                    raise DatabaseError('invalid_attribute_range','Bounds must be ordered numbers or strings of the same type',422)
        if name=='VAL':
            allowed.add('missingPolicy')
            if params.get('missingPolicy','include') not in ('include','omit','error'):
                raise DatabaseError('invalid_missing_policy',str(params.get('missingPolicy')),422)
        if set(params)-allowed:raise DatabaseError('unknown_query_parameter',str(sorted(set(params)-allowed)),422)

    def apply(self,name,items,params,limit=100000):
        result=_Results(limit)
        if name in ('OPSCR','ONSCR','OPSCRC','ONSCRC'):
            relation_ids=self.relation_ids(params)
        else: relation_ids=None
        if name in ('OPSCC','ONSCC','OPSCRC','ONSCRC'):
            cls=params.get('classId')
            if cls not in self.nodes or self.nodes[cls].get('type')=='hyperclass':
                raise DatabaseError('invalid_class_restriction',str(cls),422)
        for item in items:
            identity=item['id']
            if name=='OBJ':
                result.extend(_ref('object',o['id']) for o in self.objects.values() if o['classId']==identity)
            elif name=='OBJOF': result.append(_ref('class',self.objects[identity]['classId']))
            elif name=='EFF': result.extend(_ref('objectLink',e['id'],**({'direction':'reverse'} if item.get('direction')=='reverse' else {})) for e in self.edges.values() if e['classLinkId']==identity)
            elif name=='EFFOF':
                definition=self.edges[identity]['classLinkId'];result.append(_ref(self.link_type(definition),definition,**({'direction':'reverse'} if item.get('direction')=='reverse' else {})))
            elif name.startswith(('OPSC','ONSC')):
                outgoing=name.startswith('OPSC')
                for edge in (self.outgoing if outgoing else self.incoming)[identity]:
                    if relation_ids is not None and edge['classLinkId'] not in relation_ids: continue
                    opposite=edge['targetObjectId'] if outgoing else edge['sourceObjectId']
                    if name in ('OPSCC','ONSCC','OPSCRC','ONSCRC') and self.objects[opposite]['classId']!=params['classId']: continue
                    result.append(_ref('objectLink',edge['id']))
            elif name in ('OINI','OFIN'):
                reverse=item.get('direction')=='reverse'
                key='sourceObjectId' if (name=='OINI')!=reverse else 'targetObjectId'
                result.append(_ref('object',self.edges[identity][key]))
            elif name in ('OATT','OATTN'):
                attrs=self.effective[self.objects[identity]['classId']]
                if name=='OATTN':
                    attrs={a for a in attrs if self.attributes[a][1].get('name')==params.get('name')}
                    if len(attrs)>1: raise DatabaseError('ambiguous_attribute',str(params.get('name')),422)
                    if 'equals' in params:
                        assigned={v['attributeId']:v['value'] for v in self.objects[identity].get('attributeValues',[])}
                        attrs={a for a in attrs if a in assigned and _typed_equal(assigned[a],params['equals'])}
                    elif 'range' in params:
                        assigned={v['attributeId']:v['value'] for v in self.objects[identity].get('attributeValues',[])}
                        attrs={a for a in attrs if a in assigned and _in_range(assigned[a],params['range'])}
                result.extend(self.oa(identity,a) for a in sorted(attrs))
            elif name=='OATTOF': result.append(_ref('object',_parts('oa:',identity)[0]))
            elif name=='VATTOF':
                obj,attr=_parts('oa:',identity);cls=self.objects[obj]['classId'];owner,_=self.attributes[attr]
                result.append(_ref('classAttribute',attr if owner['id']==cls else _virtual('ca:',cls,attr),
                    effectiveClassId=cls,origin=_ref('hyperattribute' if owner.get('type')=='hyperclass' else 'classAttribute',attr)))
            elif name=='VATT':
                if identity.startswith('ca:'): cls,attr=_parts('ca:',identity)
                else:
                    owner,_=self.attributes[identity];cls,attr=owner['id'],identity
                result.extend(self.oa(o['id'],attr) for o in self.objects.values() if o['classId']==cls)
            elif name=='VAL':
                obj,attr=_parts('oa:',identity)
                match=next((v for v in self.objects[obj].get('attributeValues',[]) if v['attributeId']==attr),None)
                policy=params.get('missingPolicy','include')
                if policy not in ('include','omit','error'): raise DatabaseError('invalid_missing_policy',policy,422)
                if match is None and policy=='error': raise DatabaseError('missing_value',identity,422)
                if match is None and policy=='omit': continue
                entry=dict(source=item,state='missing' if match is None else 'known')
                if match is not None: entry['value']=copy.deepcopy(match['value'])
                result.append(entry)
        return result


def execute_query(snapshot,request):
    if not isinstance(request,dict): raise DatabaseError('invalid_query','Request must be an object',422)
    allowed={'input','steps','expectedRevision','pageSize','maxResults','maxPaths','startObjectIds'}
    if set(request)-allowed:raise DatabaseError('unknown_query_parameter',str(sorted(set(request)-allowed)),422)
    if 'input' in request and 'startObjectIds' in request:raise DatabaseError('invalid_query','Choose typed input or traversal starts',422)
    limit=_limit(request,'maxResults',100000)
    index=QueryIndex(snapshot)
    metadata=dict(profile=PROFILE,structureId=index.scope,revision=snapshot['metadata']['revision'],complete=True,truncated=False)
    if 'startObjectIds' in request:
        return _traverse(index,request,metadata)
    selection=request.get('input',{})
    if not isinstance(selection,dict): raise DatabaseError('invalid_query','Input must be an object',422)
    if set(selection)-{'type','ids','items'} or ('ids' in selection and 'items' in selection):
        raise DatabaseError('invalid_query','Input accepts type and either ids or items',422)
    kind=selection.get('type')
    kinds={'class','hyperclass','classAttribute','hyperattribute','classLink','hyperlink','mixedLink','definition','object','objectLink','objectAttribute','values'}
    if not isinstance(kind,str) or kind not in kinds: raise DatabaseError('invalid_input_type',str(kind),422)
    items=selection.get('items')
    if items is None:
        identities=selection.get('ids',[])
        if not isinstance(identities,list) or any(not isinstance(i,str) or not i for i in identities):
            raise DatabaseError('invalid_query','ids must be an array of identity strings',422)
        if len(identities)>100000:raise DatabaseError('evaluation_limit','Too many input references',422)
        items=[_ref(index.link_type(i) if kind=='definition' and i in index.links else kind,i) for i in identities]
    if not isinstance(items,list) or not kind: raise DatabaseError('invalid_query','Typed input required',422)
    if len(items)>100000:raise DatabaseError('evaluation_limit','Too many input references',422)
    if kind=='values':
        for item in items:
            if not isinstance(item,dict) or not isinstance(item.get('source'),dict): raise DatabaseError('invalid_value_reference','Value source required',422)
            index.verify(item['source'])
            if item['source']['type']!='objectAttribute': raise DatabaseError('invalid_value_reference','Object attribute source required',422)
            actual=index.apply('VAL',[item['source']],{})[0]
            if json.dumps(actual,sort_keys=True,separators=(',',':'))!=json.dumps(item,sort_keys=True,separators=(',',':')):
                raise DatabaseError('stale_value_reference','Value does not match the selected snapshot',409)
    else:
        if any(not isinstance(i,dict) or (i.get('type')!=kind and not (kind=='definition' and i.get('type') in ('classLink','hyperlink','mixedLink'))) for i in items):
            raise DatabaseError('mixed_input_types','Input must be homogeneous',422)
        for item in items: index.verify(item)
    steps=request.get('steps',[])
    if not isinstance(steps,list) or len(steps)>64: raise DatabaseError('query_limit','At most 64 steps',422)
    # Validate all signatures before evaluation; empty data cannot hide an invalid pipeline.
    current=kind
    for step in steps:
        if not isinstance(step,dict) or not isinstance(step.get('params',{}),dict): raise DatabaseError('invalid_query','Invalid step/params',422)
        if set(step)-{'functor','params'}:raise DatabaseError('unknown_query_parameter',str(step),422)
        name=step.get('functor')
        if not isinstance(name,str) or name not in SIGNATURES: raise DatabaseError('unsupported_functor',str(name),501)
        required,output=SIGNATURES[name]
        if current=='scalar' or (required not in ('*',current) and not (required=='definition' and current in ('classLink','hyperlink','mixedLink','definition'))):
            raise DatabaseError('query_type_mismatch',f'{name}: {current} -> {required}',422)
        index.validate_params(name,step.get('params',{}))
        current=output
    if kind=='values': items=list({i['source']['id']:i for i in items}.values())
    else: items=_unique(items)
    if len(items)>limit:raise DatabaseError('evaluation_limit','Complete input exceeds maxResults',422)
    for step in steps:
        name=step['functor'];params=step.get('params',{})
        if name=='CARD': return dict(metadata,type='scalar',value=len(items))
        if name=='SIGMA':
            return dict(metadata,type='scalar',value=_sum_values(items),valueType='decimal')
        items=index.apply(name,items,params,limit)
        kind=SIGNATURES[name][1]
        if kind!='values': items=_unique(items)
        if len(items)>limit: raise DatabaseError('evaluation_limit','Complete result exceeds maxResults',422)
    return dict(metadata,type=kind,items=items,ids=[i['id'] for i in items] if kind!='values' else [],count=len(items))


def _traverse(index,request,metadata):
    if not isinstance(request['startObjectIds'],list) or any(not isinstance(i,str) or not i for i in request['startObjectIds']):
        raise DatabaseError('invalid_traversal','startObjectIds must be an array of identity strings',422)
    if len(request['startObjectIds'])>100000:raise DatabaseError('evaluation_limit','Too many start references',422)
    starts=sorted(set(request['startObjectIds']))
    for identity in starts: index.verify(_ref('object',identity))
    steps=request.get('steps',[])
    limit=_limit(request,'maxPaths',10000)
    if not isinstance(steps,list): raise DatabaseError('invalid_traversal','steps must be an array',422)
    if len(steps)>64: raise DatabaseError('query_limit','Too many steps',422)
    for step in steps:
        if not isinstance(step,dict) or step.get('kind') not in ('direct','inverse','homogeneous') or not isinstance(step.get('linkId'),str) or step.get('linkId') not in index.links:
            raise DatabaseError('invalid_traversal',str(step),422)
        if set(step)-{'kind','linkId'}:raise DatabaseError('unknown_query_parameter',str(step),422)
    if len(starts)>limit:raise DatabaseError('evaluation_limit','Complete starting paths exceed maxPaths',422)
    paths=[dict(objectIds=[i],objectLinkIds=[],directions=[]) for i in starts]
    for step in steps:
        following=[]
        for path in paths:
            source=path['objectIds'][-1]
            for direction in (('direct','inverse') if step['kind']=='homogeneous' else (step['kind'],)):
                edges=index.outgoing[source] if direction=='direct' else index.incoming[source]
                for edge in edges:
                    if edge['classLinkId']!=step['linkId']: continue
                    target=edge['targetObjectId'] if direction=='direct' else edge['sourceObjectId']
                    following.append(dict(objectIds=path['objectIds']+[target],objectLinkIds=path['objectLinkIds']+[edge['id']],directions=path['directions']+[direction]))
                    if len(following)>limit: raise DatabaseError('evaluation_limit','Complete traversal exceeds maxPaths',422)
        paths=following
    paths.sort(key=lambda p:(p['objectIds'],p['objectLinkIds'],p['directions']))
    return dict(metadata,valid=True,objectIds=sorted({p['objectIds'][-1] for p in paths}),paths=paths,pathCount=len(paths))
