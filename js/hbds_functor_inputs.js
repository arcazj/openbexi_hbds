// Formal arguments from ch. 10.2, pp. 33–39. Prefixes are separate from these arguments.
const fields = {
  targetClass: {key:'endpoint', label:'Target class', types:['class'], all:'All classes'},
  sourceClass: {key:'endpoint', label:'Source class', types:['class'], all:'All classes'},
  targetObject: {key:'endpoint', label:'Target object', types:['object'], all:'All objects'},
  relation: {key:'relation', label:'Relationship', types:['relation','classLink','hyperlink','mixedLink']},
  classAttribute: {key:'attribute', label:'Attribute declaration', types:['classAttribute','hyperattribute']}
};
const parameters = {
  COUPLE:['targetClass'], OCOUPLE:['targetObject'],
  PSCR:['relation'], NSCR:['relation'], OPSCR:['relation'], ONSCR:['relation'],
  OPSCC:['targetClass'], ONSCC:['sourceClass'], OPSCRC:['relation','targetClass'], ONSCRC:['relation','sourceClass'],
  OATTN:['classAttribute'], 'app.withoutOutgoingRelation':['relation']
};
export function functorOperands(name) {
  return (parameters[name] || []).map(formal => {
    const field={formal,...fields[formal]};
    if (formal==='relation' && ['PSCR','NSCR'].includes(name)) field.types=['relation','classLink'];
    return field;
  });
}
// Earlier figure labels on pp. 19–20; the p. 22 recap supplies the execution names.
export const sourceSpellings=Object.freeze({LREL:'CREL',HLREL:'HREL',ELREL:'EREL',EHLREL:'EHREL',
  APROP:'CPROP',HAPROP:'HCPROP',EAPROP:'EPROP',EHAPROP:'EHPROP'});
export function functorHint(entry) {
  const spelling=sourceSpellings[entry.name];
  return spelling ? entry.description+' · Printed as '+spelling : entry.description;
}
const instanceTypes=new Set(['object','objectAttribute','objectLink','oStructure','values','scalar']);
export const metadataFunctor=entry=>entry.name==='CARD' || ![...entry.inputTypes,entry.outputType].some(type=>instanceTypes.has(type));
export function prefixLabel(name, fallback) {
  if (name === 'COUPLE') return 'Source class';
  if (name === 'OCOUPLE') return 'Source object';
  return fallback;
}
export function componentKind(name) {
  if (['ACOMP','HACOMP','OACOMP','EACOMP','EHACOMP'].includes(name)) return 'group';
  if (['MLCOMP','HMLCOMP','EMLCOMP','EHMLCOMP'].includes(name)) return 'multilink';
  return null;
}
