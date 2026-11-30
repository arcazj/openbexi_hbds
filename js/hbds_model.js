import * as THREE from 'three';
import { PRODUCTION_ROOT, PRODUCTION_MANIFEST, productionModelPath, structureRegistryEntries } from './hbds_structure_registry.js?v=release-2.7.1';
import { optimizeModelLayout } from './hbds_layout.js?v=release-2.7.1';
import { Loader as ClassLoader, createClass as createClassMesh, updateLabelFontSizes, clearLabelRegistry as clearClassLabelRegistry, createClassData, updateClassData, normalizeClassData, validateClassData } from './hbds_class.js?v=release-2.7.1';
import { Loader as HyperClassLoader, createHyperClass, updateLabelFontSizes as updateHyperClassLabelFontSizes, clearHyperclassLabelRegistry, createHyperclassData, updateHyperclassData, normalizeHyperclassData, validateHyperclassData, addChildData, removeChildData } from './hbds_hyperclass_class.js?v=release-2.7.1';
import { createLinkBetweenClass, updateLinkFontSizes, recalculateAllLinks, clearLinkRegistry, createLinkData, updateLinkData, normalizeLinkData, validateLinkData } from './hbds_class_link.js?v=release-2.7.1';
import { createLinkBetweenHyperClass, updateLinkFontSizes as updateHyperClassLinkFontSizes } from './hbds_hyperclass_link.js?v=release-2.7.1';
import { initModelOverview as initModelOverviewPanel, updateModelOverview as updateModelOverviewPanel } from './hbds_model_overview.js?v=overview-module-20260530a';
import {
  normalizeSemanticModel,
  normalizeObjectData,
  normalizeObjectLinkData,
  normalizeMembershipData,
  normalizeInheritanceData,
  validateSemanticModel
} from './hbds_semantics.js?v=semantic-v1-20260718a';
import { validateSemanticProfiles } from './hbds_semantic_profiles.js?v=semantic-v1-20260718a';
export { drawOverviewHyperclasses, drawOverviewClasses, drawOverviewLinks, updateOverviewViewport } from './hbds_model_overview.js?v=overview-module-20260530a';
export {
  HBDS_SEMANTIC_VERSION,
  HBDS_SEMANTICS_VERSION,
  hasSemanticLayer,
  normalizeAttributeValue,
  normalizeObjectData,
  normalizeObjectLinkData,
  normalizeMembershipData,
  normalizeInheritanceData,
  normalizeSemanticModel,
  buildSemanticIndex,
  getClassAncestors,
  getEffectiveClassAttributes,
  getEffectiveClassMemberships,
  getEffectiveHyperclassMemberships,
  getEffectiveHyperclassIds,
  getEffectiveClassLinks,
  validateSemanticModel
} from './hbds_semantics.js?v=semantic-v1-20260718a';
export {
  SEMANTIC_PROFILE_IDS,
  resolveEnabledSemanticProfiles,
  validateUnitSemanticValue,
  validateTemporalSemanticValue,
  validateGeospatialSemanticValue,
  validateFuzzySemanticValue,
  validatePrototypeSemanticValue,
  validateSemanticProfiles
} from './hbds_semantic_profiles.js?v=semantic-v1-20260718a';

export const DEFAULT_SCENE_SETTINGS = {
  background: '#eef2f6',
  ambient: 0.82,
  front: 0.16,
  sources: [
    { intensity: 0.14, direction: { x: -5, y: 7, z: 13 } },
    { intensity: 0.1, direction: { x: 8, y: -6, z: 10 } }
  ]
};

export const DEFAULT_LAYOUT_SETTINGS = {
  algorithm: 'grid',
  separateLinks: true
};
export const DEFAULT_FONT_SETTINGS = {
  size: 12,
  family: 'Arial, sans-serif',
  bold: false,
  titleBold: true,
  italic: false,
  underline: false,
  classSize: null,
  hyperclassSize: null,
  attributeSize: null,
  linkSize: null
};
export const MAX_FONT_SIZE = 72;
const DEFAULT_FIT_PADDING = 1.08;
const SMALL_MODEL_MAX_FIT_SUBJECTS = 2;
const SMALL_MODEL_FIT_PADDING = 1.35;
const SAVED_VIEW_FIT_MODE = 'userView';

let data = { hypergraph: { class: [], link: [] } };
const modelRuntime={ classById:new Map(), linkGroups:[], diagramGroup:null, draggableObjects:[], sceneGeneration:0, optimizedLayout:false };

function disposeDiagramResources(root) {
  const disposedGeometries=new Set();
  const disposedMaterials=new Set();
  const disposedTextures=new Set();
  const disposeTexture=value=>{
    if(!value) return;
    if(value.isTexture===true){
      if(!disposedTextures.has(value)){
        disposedTextures.add(value);
        value.dispose?.();
      }
      return;
    }
    if(Array.isArray(value)) value.forEach(disposeTexture);
  };
  root?.traverse(object=>{
    if(object.geometry&&!disposedGeometries.has(object.geometry)){
      disposedGeometries.add(object.geometry);
      object.geometry.dispose?.();
    }
    const materials=Array.isArray(object.material)?object.material:[object.material];
    materials.filter(Boolean).forEach(material=>{
      if(disposedMaterials.has(material)) return;
      disposedMaterials.add(material);
      Object.values(material).forEach(disposeTexture);
      Object.values(material.uniforms||{}).forEach(uniform=>disposeTexture(uniform?.value));
      material.dispose?.();
    });
    if(object.isCSS2DObject) object.element?.remove?.();
  });
}
const HIDDEN_MODEL_VALUES = new Set([
  'HBDS/hyperclasse_human_and_car/hyperclasse_human_and_car.json',
  'HBDS/hyperclasse_link_human_and_car/hyperclasse_link_human_and_car.json'
]);
const CLASS_BODY_TYPES = new Set(['rectangle','image','shape']);
const CLASS_IMAGE_FITS = new Set(['contain','cover']);
const CLASS_SURFACE_MATERIALS = new Set(['metallic','flat','basic','matte','mat','glossy','shine','shiny','plastic','glass','transparent']);
const LINK_ARROW_TYPES = new Set(['triangle','outline','chevron','double-chevron','triple-chevron','filled-triangle','hollow-triangle','dotted','bar-arrow','double-bar-arrow','cone','diamond','none']);
const LINK_ARROW_DIRECTIONS = new Set(['source-to-target','target-to-source','bidirectional','none']);
const LINK_LINE_STYLES = new Set(['solid','dashed','dotted','thick','thin']);
const CLASS_SHAPE_TYPES = new Set([
  'roundedRectangle',
  'rectangle',
  'square',
  'circle',
  'ellipse',
  'diamond',
  'triangle',
  'pentagon',
  'hexagon',
  'octagon',
  'star',
  'capsule',
  'parallelogram',
  'trapezoid',
  'invertedTrapezoid',
  'document',
  'paperTape',
  'predefinedProcess',
  'manualInput',
  'database',
  'directAccessStorage',
  'internalStorage',
  'display',
  'storedData',
  'triangleDown',
  'circlePlus',
  'circleX',
  'offPageConnector',
  'braceLeft',
  'braceRight',
  'textLines',
  'bracketedList',
  'table',
  'tableColumns',
  'tableRows'
]);
const clone=(v)=>typeof structuredClone==='function'?structuredClone(v):JSON.parse(JSON.stringify(v));
const nextId=(p)=>`${p}_${Math.random().toString(36).slice(2,8)}`;
export const getData=()=>data;
export function normalizeData(inputData){
  const m=clone(inputData||{}); m.hypergraph=m.hypergraph||{};
  m.metadata=normalizeModelMetadata({
    ...(m.layout!==undefined?{layout:m.layout}:{}),
    ...(m.sceneSettings!==undefined?{sceneSettings:m.sceneSettings}:{}),
    ...(m.hypergraph.metadata||{}),
    ...(m.metadata||{})
  });
  const legacyRelationships=Array.isArray(m.hypergraph.relationships)
    ? m.hypergraph.relationships
    : (Array.isArray(m.hypergraph.relationship)?m.hypergraph.relationship:[]);
  const normalizedLegacyLinks=legacyRelationships.map(rel=>({
    ...rel,
    sourceClassId:rel.sourceClassId??rel.source,
    targetClassId:rel.targetClassId??rel.target,
    name:rel.name||rel.label||''
  }));
  if(Array.isArray(m.hypergraph.hyperclass) && (!Array.isArray(m.hypergraph.class) || m.hypergraph.class.length===0)){
    const flattened=[];
    for(const rawHyperclass of m.hypergraph.hyperclass){
      const hyperclass={...rawHyperclass,type:'hyperclass',children:[]};
      delete hyperclass.classes;
      flattened.push(hyperclass);
      const nestedClasses=Array.isArray(rawHyperclass?.classes)?rawHyperclass.classes:[];
      for(const child of nestedClasses){
        const childNode={...child,attributes:Array.isArray(child.attributes)?child.attributes:child.specific_attributes||[],parentClassId:hyperclass.id};
        delete childNode.specific_attributes;
        flattened.push(childNode);
        hyperclass.children.push(childNode.id);
      }
    }
    if(Array.isArray(m.hypergraph.class)) flattened.push(...m.hypergraph.class);
    m.hypergraph.class=flattened;
    m.hypergraph.link=normalizedLegacyLinks.length
      ? normalizedLegacyLinks
      : (Array.isArray(m.hypergraph.link)?m.hypergraph.link:[]);
  }
  m.hypergraph.class=Array.isArray(m.hypergraph.class)?m.hypergraph.class:[];
  m.hypergraph.link=normalizedLegacyLinks.length
    ? normalizedLegacyLinks
    : (Array.isArray(m.hypergraph.link)?m.hypergraph.link:[]);
  const ids=new Set(); const byId=new Map();
  m.hypergraph.class=m.hypergraph.class.map((n,i)=>{let x=n||{}; if(x.type==='hyperclass') x=normalizeHyperclassData(x); else x=normalizeClassData(x); x.id=x.id??nextId('node'); while(ids.has(x.id)) x.id=nextId('node'); ids.add(x.id); x.name=x.name||`Node ${i+1}`; x.attributes=Array.isArray(x.attributes)?x.attributes:[]; if(x.type==='hyperclass') x.children=Array.isArray(x.children)?x.children:[]; byId.set(x.id,x); return x;});
  for(const n of m.hypergraph.class){ if(n.parentClassId && (!byId.has(n.parentClassId)||byId.get(n.parentClassId).type!=='hyperclass')) n.parentClassId=null; }
  for(const h of m.hypergraph.class.filter(n=>n.type==='hyperclass')){ h.children=(h.children||[]).filter(id=>byId.has(id)); for(const cid of h.children){byId.get(cid).parentClassId=h.id;} }
  m.hypergraph.link=m.hypergraph.link.map(l=>normalizeLinkData(l)).filter(l=>l.sourceClassId&&l.targetClassId&&byId.has(l.sourceClassId)&&byId.has(l.targetClassId));
  return normalizeSemanticModel(m);
}
export function normalizeModelMetadata(metadata={}){
  const source=metadata&&typeof metadata==='object'?metadata:{};
  return {
    ...source,
    sceneSettings:normalizeSceneSettings(source.sceneSettings || source.scene || source.settings),
    layout:normalizeLayoutSettings(source.layout),
    font:normalizeFontSettings(source.font || source.fontSettings || source.labelFont)
  };
}
export function normalizeSceneSettings(settings={}){
  const source=settings&&typeof settings==='object'?settings:{};
  const legacySourceOne=source.sourceOne || source.keyLight || {};
  const legacySourceTwo=source.sourceTwo || source.fillLight || {};
  const sources=Array.isArray(source.sources)&&source.sources.length
    ? source.sources
    : [
        {
          intensity:source.key ?? legacySourceOne.intensity,
          direction:legacySourceOne.direction || { x:source.keyX, y:source.keyY, z:source.keyZ }
        },
        {
          intensity:source.fill ?? legacySourceTwo.intensity,
          direction:legacySourceTwo.direction || { x:source.fillX, y:source.fillY, z:source.fillZ }
        }
      ];
  return {
    background:normalizeHexColor(source.background, DEFAULT_SCENE_SETTINGS.background),
    ambient:toFiniteNumber(source.ambient, DEFAULT_SCENE_SETTINGS.ambient),
    front:toFiniteNumber(source.front, DEFAULT_SCENE_SETTINGS.front),
    sources:[
      normalizeLightSource(sources[0], DEFAULT_SCENE_SETTINGS.sources[0]),
      normalizeLightSource(sources[1], DEFAULT_SCENE_SETTINGS.sources[1])
    ]
  };
}
export function normalizeLayoutSettings(layout={}){
  if(typeof layout==='string') return { algorithm:normalizeLayoutAlgorithm(layout), separateLinks:true };
  const source=layout&&typeof layout==='object'?layout:{};
  const rootFitSource=hasFitMetricFields(source)?source:null;
  const fit=normalizeFitSettings(source.fit ?? source.fitMetrics ?? rootFitSource);
  const normalized={ ...source, algorithm:normalizeLayoutAlgorithm(source.algorithm), separateLinks:source.separateLinks!==false };
  delete normalized.fitMetrics;
  if(fit) normalized.fit=fit;
  else if('fit' in source) normalized.fit=null;
  return normalized;
}
export function normalizeFontSettings(font={},fallback=DEFAULT_FONT_SETTINGS){
  const source=font&&typeof font==='object'?font:{};
  const base=fallback&&typeof fallback==='object'?fallback:DEFAULT_FONT_SETTINGS;
  return {
    size:clampFontSize(source.size ?? source.fontSize ?? source.labelFontSize, base.size ?? DEFAULT_FONT_SETTINGS.size),
    family:normalizeFontFamily(source.family ?? source.fontFamily, base.family ?? DEFAULT_FONT_SETTINGS.family),
    bold:toBooleanFontValue(source.bold ?? source.fontWeight, base.bold ?? DEFAULT_FONT_SETTINGS.bold),
    titleBold:toBooleanFontValue(source.titleBold, base.titleBold ?? true),
    italic:toBooleanFontValue(source.italic ?? source.fontStyle, base.italic ?? DEFAULT_FONT_SETTINGS.italic),
    underline:toBooleanFontValue(source.underline ?? source.textDecoration ?? source.textDecorationLine, base.underline ?? DEFAULT_FONT_SETTINGS.underline),
    classSize:normalizeOptionalFontSize(source.classSize ?? source.classFontSize, base.classSize ?? null),
    hyperclassSize:normalizeOptionalFontSize(source.hyperclassSize ?? source.hyperClassSize ?? source.hyperclassFontSize, base.hyperclassSize ?? null),
    attributeSize:normalizeOptionalFontSize(source.attributeSize ?? source.attributeFontSize, base.attributeSize ?? null),
    linkSize:normalizeOptionalFontSize(source.linkSize ?? source.linkFontSize ?? source.linkLabelSize, base.linkSize ?? null)
  };
}
export function getFontSettingsForTextType(fontSettings={},textType='class'){
  const base=normalizeFontSettings(fontSettings);
  const key={
    class:'classSize',
    hyperclass:'hyperclassSize',
    attribute:'attributeSize',
    link:'linkSize'
  }[textType] || 'classSize';
  const typeSize=base[key];
  return {
    ...base,
    bold: (textType === 'class' || textType === 'hyperclass') ? base.titleBold : base.bold,
    size:typeSize ?? Math.min(MAX_FONT_SIZE, base.size * (textType === 'attribute' ? 2 : 1))
  };
}
export function getSceneSettings(currentData=data){
  return clone(normalizeSceneSettings(currentData?.metadata?.sceneSettings));
}
export function getLayoutSettings(currentData=data){
  return clone(normalizeLayoutSettings(currentData?.metadata?.layout));
}
export function getFontSettings(currentData=data){
  return clone(normalizeFontSettings(currentData?.metadata?.font));
}
export function setSceneSettings(sceneSettings, options={}){
  data=normalizeData({ ...data, metadata:{ ...(data.metadata||{}), sceneSettings } });
  if(options.applyContext!==false) applyDataMetadataToContext(options.context);
  if(options.refresh===true) refreshSceneFromData(options.context);
  return getSceneSettings();
}
export function setLayoutSettings(layoutSettings, options={}){
  data=normalizeData({ ...data, metadata:{ ...(data.metadata||{}), layout:layoutSettings } });
  if(options.applyContext!==false) applyDataMetadataToContext(options.context);
  if(options.refresh===true) refreshSceneFromData(options.context);
  return getLayoutSettings();
}
export function setFontSettings(fontSettings, options={}){
  data=normalizeData({ ...data, metadata:{ ...(data.metadata||{}), font:fontSettings } });
  if(options.applyContext!==false) applyDataMetadataToContext(options.context);
  if(options.refresh===true) refreshSceneFromData(options.context);
  return getFontSettings();
}
function normalizeLightSource(source={},fallback){
  const direction=source?.direction || {};
  return {
    intensity:toFiniteNumber(source?.intensity, fallback.intensity),
    direction:{
      x:toFiniteNumber(direction.x, fallback.direction.x),
      y:toFiniteNumber(direction.y, fallback.direction.y),
      z:toFiniteNumber(direction.z, fallback.direction.z)
    }
  };
}
function normalizeHexColor(value,fallback){
  const clean=String(value||'').trim();
  if(/^#[0-9a-f]{6}$/i.test(clean)) return clean;
  if(/^#[0-9a-f]{3}$/i.test(clean)) return `#${clean.slice(1).split('').map(c=>c+c).join('')}`;
  return fallback;
}
function toFiniteNumber(value,fallback){
  const number=Number(value);
  return Number.isFinite(number)?number:fallback;
}
function toPositiveNumber(value,fallback){
  const number=toFiniteNumber(value,fallback);
  return number>0?number:fallback;
}
function clampFontSize(value,fallback=DEFAULT_FONT_SETTINGS.size){
  return THREE.MathUtils.clamp(toPositiveNumber(value,fallback),1,MAX_FONT_SIZE);
}
function normalizeOptionalFontSize(value,fallback=null){
  if(value===undefined||value===null||value===''){
    return fallback===undefined||fallback===null||fallback==='' ? null : clampFontSize(fallback);
  }
  return clampFontSize(value);
}
function normalizeFontFamily(value,fallback){
  const clean=String(value??'').trim();
  return clean||fallback||DEFAULT_FONT_SETTINGS.family;
}
function toBooleanFontValue(value,fallback=false){
  if(value===undefined||value===null||value==='') return Boolean(fallback);
  if(typeof value==='boolean') return value;
  if(typeof value==='number') return value>=600||value===1;
  const clean=String(value).trim().toLowerCase();
  if(['true','1','yes','bold','bolder','600','700','800','900','italic','underline'].includes(clean)) return true;
  if(['false','0','no','normal','none','lighter','400'].includes(clean)) return false;
  const numeric=Number(clean);
  if(Number.isFinite(numeric)) return numeric>=600||numeric===1;
  return Boolean(fallback);
}
function roundFitNumber(value){
  const number=Number(value);
  return Number.isFinite(number)?Number(number.toFixed(4)):0;
}
function hasFitMetricFields(source={}){
  return [
    'fitHeightDistance',
    'fitWidthDistance',
    'distance',
    'diagramWidth',
    'diagramHeight',
    'diagramDepth',
    'radius',
    'cameraAspect',
    'cameraFov',
    'padding'
  ].some(key=>source?.[key]!==undefined);
}
function normalizeFitSettings(fit){
  if(!fit || typeof fit!=='object') return null;
  const center=fit.center&&typeof fit.center==='object'
    ? {
        x:toFiniteNumber(fit.center.x,0),
        y:toFiniteNumber(fit.center.y,0),
        z:toFiniteNumber(fit.center.z,0)
      }
    : { x:0, y:0, z:0 };
  const mode=String(fit.mode || fit.fitMode || '');
  const savedView=fit.savedView===true || fit.preserveView===true || mode===SAVED_VIEW_FIT_MODE;
  const subjectCount=Math.max(0,Math.round(toFiniteNumber(fit.subjectCount,0)));
  const normalized={
    padding:toFiniteNumber(fit.padding,DEFAULT_FIT_PADDING),
    fitHeightDistance:toFiniteNumber(fit.fitHeightDistance ?? fit.heightDistance,0),
    fitWidthDistance:toFiniteNumber(fit.fitWidthDistance ?? fit.widthDistance,0),
    distance:toFiniteNumber(fit.distance,0),
    diagramWidth:toFiniteNumber(fit.diagramWidth ?? fit.width,0),
    diagramHeight:toFiniteNumber(fit.diagramHeight ?? fit.height,0),
    diagramDepth:toFiniteNumber(fit.diagramDepth ?? fit.depth,0),
    radius:toFiniteNumber(fit.radius,0),
    center,
    cameraAspect:toFiniteNumber(fit.cameraAspect ?? fit.aspect,1),
    cameraFov:toFiniteNumber(fit.cameraFov ?? fit.fov,50)
  };
  if(mode) normalized.mode=mode;
  if(savedView) normalized.savedView=true;
  if(subjectCount) normalized.subjectCount=subjectCount;
  return normalized;
}
function normalizeLayoutAlgorithm(value){
  const clean=String(value||'none').toLowerCase();
  return ['none','grid','hierarchy','radial'].includes(clean)?clean:'none';
}
function applyDataMetadataToContext(context){
  if(!context) return;
  context.applyModelSceneSettings?.(getSceneSettings());
  context.applyModelLayoutSettings?.(getLayoutSettings());
  context.applyModelFontSettings?.(getFontSettings());
  applyFitMetadataToContext(context,{ updateOverview:true, preserveMetadata:true });
}
export function validateData(currentData=data){
  const e=[],w=[];
  const hg=currentData?.hypergraph;
  if(!Array.isArray(hg?.class)) e.push('missing hypergraph.class');
  if(!Array.isArray(hg?.link)) e.push('missing hypergraph.link');
  const ids=new Set();
  const byId=new Map();
  for(const c of hg?.class||[]){
    if(ids.has(c.id)) e.push(`duplicate class id ${c.id}`);
    ids.add(c.id);
    byId.set(c.id,c);
    if(!Array.isArray(c.attributes)) e.push(`invalid attributes for ${c.id}`);
    validateClassBodyRendering(c,w);
  }
  const lids=new Set();
  for(const l of hg?.link||[]){
    if(l.id&&lids.has(l.id)) e.push(`duplicate link id ${l.id}`);
    if(l.id) lids.add(l.id);
    if(!byId.has(l.sourceClassId)) e.push(`missing link source ${l.sourceClassId}`);
    if(!byId.has(l.targetClassId)) e.push(`missing link target ${l.targetClassId}`);
    validateLinkRendering(l,w);
  }
  const semanticValidation=validateSemanticModel(currentData);
  e.push(...semanticValidation.errors);
  w.push(...semanticValidation.warnings);
  const profileValidation=validateSemanticProfiles(currentData);
  e.push(...profileValidation.errors);
  w.push(...profileValidation.warnings);
  return {valid:e.length===0,errors:e,warnings:w};
}
function validateLinkRendering(link,warnings){
  const rendering=link?.rendering||{};
  const arrowType=rendering.arrowType ?? rendering.arrowheadType;
  if(arrowType!==undefined&&!LINK_ARROW_TYPES.has(String(arrowType))){
    warnings.push(`link ${link.id||'(unnamed)'} has unsupported arrowType ${arrowType}`);
  }
  if(rendering.arrowDirection!==undefined&&!LINK_ARROW_DIRECTIONS.has(String(rendering.arrowDirection))){
    warnings.push(`link ${link.id||'(unnamed)'} has unsupported arrowDirection ${rendering.arrowDirection}`);
  }
  if(rendering.lineStyle!==undefined&&!LINK_LINE_STYLES.has(String(rendering.lineStyle))){
    warnings.push(`link ${link.id||'(unnamed)'} has unsupported lineStyle ${rendering.lineStyle}`);
  }
}
function validateClassBodyRendering(node,warnings){
  const renderingClass=node?.rendering?.class||{};
  validateClassSurfaceRendering(node,renderingClass,warnings);
  const hasBodyFields=['bodyType','imageSrc','imageFit','shapeType'].some(key=>renderingClass[key]!==undefined);
  if(node?.type==='hyperclass'){
    if(hasBodyFields) warnings.push(`hyperclass ${node.id} ignores image/shape body rendering fields`);
    return;
  }
  const bodyType=renderingClass.bodyType;
  if(bodyType!==undefined&&!CLASS_BODY_TYPES.has(bodyType)){
    warnings.push(`class ${node.id} has unsupported bodyType ${bodyType}`);
    return;
  }
  if(bodyType==='image'){
    if(!renderingClass.imageSrc) warnings.push(`class ${node.id} image body is missing imageSrc`);
    else if(!isAllowedClassImageSource(renderingClass.imageSrc)) warnings.push(`class ${node.id} imageSrc should be a PNG under ./images or an http(s) URL`);
    if(renderingClass.imageFit!==undefined&&!CLASS_IMAGE_FITS.has(renderingClass.imageFit)) warnings.push(`class ${node.id} has unsupported imageFit ${renderingClass.imageFit}`);
  }
  if(bodyType==='shape'&&renderingClass.shapeType!==undefined&&!CLASS_SHAPE_TYPES.has(renderingClass.shapeType)){
    warnings.push(`class ${node.id} has unsupported shapeType ${renderingClass.shapeType}`);
  }
}
function validateClassSurfaceRendering(node,renderingClass,warnings){
  const material=renderingClass.material ?? renderingClass.surfaceMaterial;
  if(material!==undefined&&!CLASS_SURFACE_MATERIALS.has(String(material).trim().toLowerCase())){
    warnings.push(`class ${node.id} has unsupported material ${material}`);
  }
  for(const key of ['metalness','roughness','opacity','emissiveIntensity']){
    if(renderingClass[key]===undefined) continue;
    const value=Number(renderingClass[key]);
    if(!Number.isFinite(value)||value<0||value>1){
      warnings.push(`class ${node.id} has invalid ${key} ${renderingClass[key]}`);
    }
  }
}
function isAllowedClassImageSource(value){
  const clean=String(value||'').trim();
  if(/^https?:\/\//i.test(clean)||/^data:image\/png[;,]/i.test(clean)) return true;
  const normalized=clean.replace(/\\/g,'/').replace(/^\.\//,'');
  return normalized.toLowerCase().startsWith('images/')&&/\.png(?:[?#].*)?$/i.test(normalized);
}
export function refreshSceneFromData(context){ if(!context) return; const {scene,setDiagramGroup,diagramGroup,setDragControls,dragControls,draggableObjects=[]}=context; const sceneGeneration=++modelRuntime.sceneGeneration; const modelFont=getFontSettings(); const classFont=getFontSettingsForTextType(modelFont,'class'); const hyperclassFont=getFontSettingsForTextType(modelFont,'hyperclass'); const attributeFont=getFontSettingsForTextType(modelFont,'attribute'); const linkFont=getFontSettingsForTextType(modelFont,'link'); clearClassLabelRegistry(); clearHyperclassLabelRegistry(); clearLinkRegistry(); if(diagramGroup){scene?.remove(diagramGroup); disposeDiagramResources(diagramGroup);}
  if(dragControls){dragControls.dispose(); setDragControls?.(null);} const dg=new THREE.Group(); scene?.add(dg); setDiagramGroup?.(dg); modelRuntime.diagramGroup=dg; modelRuntime.classById.clear(); modelRuntime.linkGroups=[];
  dg.userData.optimizedLayout=modelRuntime.optimizedLayout;
  const classLifecycle={
    isActive:()=>modelRuntime.sceneGeneration===sceneGeneration,
    onAsyncVisualChange:()=>{
      if(modelRuntime.sceneGeneration===sceneGeneration) context.renderOnce?.();
    }
  };
  for(const cd of data.hypergraph.class){ const titleFont=cd.type==='hyperclass'?hyperclassFont:classFont; const renderData={...cd,modelFont:titleFont,modelTitleFont:titleFont,modelAttributeFont:attributeFont}; const r=cd.type==='hyperclass'?createHyperClass(null,renderData):createClassMesh(renderData,classLifecycle); const m=r.classMesh; m.visible=cd.visible!==false&&cd.rendering?.visible!==false; m.userData={...m.userData,hbdsId:cd.id,modelData:clone(cd),isClassLike:true,isHyperClass:cd.type==='hyperclass',isHbdsClass:true,isLocked:cd.locked===true}; dg.add(m); modelRuntime.classById.set(cd.id,m);}
  for(const cd of data.hypergraph.class){
    const node=modelRuntime.classById.get(cd.id);
    if(!node) continue;
    const p=cd.position||{x:0,y:0,z:0};
    if(cd.parentClassId){
      const parent=modelRuntime.classById.get(cd.parentClassId);
      if(parent){
        const parentWorld=new THREE.Vector3();
        parent.getWorldPosition(parentWorld);
        parent.add(node);
        node.position.set((p.x||0)-parentWorld.x,(p.y||0)-parentWorld.y,(p.z||0)-parentWorld.z);
        continue;
      }
    }
    node.position.set(p.x||0,p.y||0,p.z||0);
  }
  for(const ld of data.hypergraph.link){ const s=modelRuntime.classById.get(ld.sourceClassId), t=modelRuntime.classById.get(ld.targetClassId); if(!s||!t) continue; const renderLinkData={...ld,modelFont:linkFont}; const linkOptions={recalculate:false,separateLinks:getLayoutSettings().separateLinks}; const r=(s.userData.isHyperClass||t.userData.isHyperClass)?createLinkBetweenHyperClass(dg,s,t,renderLinkData,linkOptions):createLinkBetweenClass(renderLinkData,modelRuntime.classById,linkOptions); if(!r) continue; r.linkGroup.visible=ld.visible!==false&&ld.rendering?.visible!==false; r.linkGroup.userData={...r.linkGroup.userData,linkData:clone(renderLinkData),sourceClassId:ld.sourceClassId,targetClassId:ld.targetClassId,isHBDSLink:true,isHbdsLink:true}; dg.add(r.linkGroup); modelRuntime.linkGroups.push(r.linkGroup);}
  draggableObjects.length=0; for(const cd of data.hypergraph.class){ const o=modelRuntime.classById.get(cd.id); if(o&&o.visible!==false&&!o.userData?.isLocked) draggableObjects.push(o); }
  modelRuntime.draggableObjects=draggableObjects;
  context.setupDragControls?.(); recalculateAllLinks(); updateLabelFontSizes(context.camera, context.renderer); updateHyperClassLabelFontSizes(context.camera, context.renderer); updateLinkFontSizes(context.camera, context.renderer); updateHyperClassLinkFontSizes(context.camera, context.renderer); context.renderOnce?.(); }
export function updateLayoutFromData(context){ recalculateAllLinks(); updateLabelFontSizes(context.camera, context.renderer); updateHyperClassLabelFontSizes(context.camera, context.renderer); updateLinkFontSizes(context.camera, context.renderer); updateHyperClassLinkFontSizes(context.camera, context.renderer); context.renderOnce?.(); }
export function updateSceneLabelScales(context){ if(!context?.camera) return; updateLabelFontSizes(context.camera, context.renderer); updateHyperClassLabelFontSizes(context.camera, context.renderer); updateLinkFontSizes(context.camera, context.renderer); updateHyperClassLinkFontSizes(context.camera, context.renderer); context.renderOnce?.(); }
export function refreshDiagramBoundsAndCamera(context, options={}){
  if(!context?.diagramGroup) return null;
  const box=fitBoxForContext(context);
  if(box.isEmpty()){
    context.diagramGroup.userData.boundingBox=null;
    context.diagramGroup.userData.boundingSphere=null;
    return null;
  }
  const sphere=box.getBoundingSphere(new THREE.Sphere());
  context.diagramGroup.userData.boundingBox=box.clone();
  context.diagramGroup.userData.boundingSphere=sphere.clone();
  if(options.fitToView && context.camera){
    const metrics=calculateFitMetrics(box,context.camera,{padding:options.padding??DEFAULT_FIT_PADDING,subjectCount:fitSubjectCount(context)});
    const dist=Math.max(metrics.distance,1);
    context.camera.position.set(sphere.center.x,sphere.center.y,sphere.center.z+dist);
    context.camera.lookAt(sphere.center);
    context.orbitControls?.target.copy(sphere.center);
    context.camera.updateProjectionMatrix();
    context.orbitControls?.update?.();
    updateSceneLabelScales(context);
    saveFitMetadata(metrics);
  }
  context.renderOnce?.();
  return {box,sphere};
}
export function fitModelToCanvas(context, options = {}) {
  if (!context?.diagramGroup || !context?.camera) return null;
  const box = fitBoxForContext(context);
  if (box.isEmpty()) return null;
  const metrics = calculateFitMetrics(box, context.camera, { ...options, subjectCount: options.subjectCount ?? fitSubjectCount(context) });
  const sphere = box.getBoundingSphere(new THREE.Sphere());
  const dist = Math.max(metrics.distance, 1);
  context.diagramGroup.userData.boundingBox = box.clone();
  context.diagramGroup.userData.boundingSphere = sphere.clone();
  context.orbitControls?.target.copy(sphere.center);
  context.camera.position.set(sphere.center.x, sphere.center.y, sphere.center.z + dist);
  context.camera.lookAt(sphere.center);
  context.camera.updateProjectionMatrix();
  context.orbitControls?.update?.();
  updateSceneLabelScales(context);
  context.renderOnce?.();
  if (options.updateOverview) updateModelOverview(context);
  if (options.updateFitMetadata !== false) saveFitMetadata(metrics);
  return { box, sphere, fit: metrics };
}

export function applyFitMetadataToContext(context, options = {}) {
  if (!context?.camera) return false;
  const fit = normalizeFitSettings(options.fit ?? getLayoutSettings().fit);
  if (!hasUsableFitSettings(fit)) return false;
  if (Number.isFinite(fit.cameraFov) && fit.cameraFov > 1 && options.applyFov !== false) {
    context.camera.fov = fit.cameraFov;
  }
  const preserveSavedView = fit.savedView === true || fit.mode === SAVED_VIEW_FIT_MODE;
  const shouldAdapt = options.adaptToCurrentViewport === false ? false : !preserveSavedView;
  const appliedFit = shouldAdapt ? normalizedCurrentFitForContext(context, fit) : fit;
  const center = new THREE.Vector3(appliedFit.center.x, appliedFit.center.y, appliedFit.center.z);
  const distance = appliedFit.distance > 0
    ? appliedFit.distance
    : (appliedFit.fitHeightDistance > 0 ? appliedFit.fitHeightDistance : (appliedFit.fitWidthDistance > 0 ? appliedFit.fitWidthDistance : 1));
  context.orbitControls?.target.copy(center);
  context.camera.position.set(center.x, center.y, center.z + distance);
  context.camera.lookAt(center);
  context.camera.updateProjectionMatrix();
  context.orbitControls?.update?.();
  updateSceneLabelScales(context);
  context.renderOnce?.();
  if (options.updateOverview) updateModelOverview(context);
  if (options.preserveMetadata !== true) saveFitMetadata(appliedFit);
  return true;
}

function calculateFitMetrics(box, camera, options = {}) {
  const sphere = box.getBoundingSphere(new THREE.Sphere());
  const size = box.getSize(new THREE.Vector3());
  const previousFit = getLayoutSettings().fit || {};
  const padding = effectiveFitPadding(options.padding ?? previousFit.padding ?? DEFAULT_FIT_PADDING, options.subjectCount);
  const fovR = camera.fov * Math.PI / 180;
  const halfWidth = Math.max(size.x / 2, 0.05);
  const halfHeight = Math.max(size.y / 2, 0.05);
  const halfDepth = Math.max(size.z / 2, 0);
  const verticalTan = Math.max(Math.tan(fovR / 2), 1e-6);
  const horizontalTan = Math.max(verticalTan * Math.max(camera.aspect, 1e-6), 1e-6);
  const fitHeightDistance = (halfHeight * padding) / verticalTan;
  const fitWidthDistance = (halfWidth * padding) / horizontalTan;
  const planarDistance = Math.max(fitHeightDistance, fitWidthDistance, 1);
  const depthAllowance = Math.min(halfDepth * padding, planarDistance * 0.08);
  const distance = planarDistance + depthAllowance;
  return {
    padding: roundFitNumber(padding),
    fitHeightDistance: roundFitNumber(fitHeightDistance),
    fitWidthDistance: roundFitNumber(fitWidthDistance),
    distance: roundFitNumber(distance),
    diagramWidth: roundFitNumber(size.x),
    diagramHeight: roundFitNumber(size.y),
    diagramDepth: roundFitNumber(size.z),
    radius: roundFitNumber(sphere.radius),
    center: {
      x: roundFitNumber(sphere.center.x),
      y: roundFitNumber(sphere.center.y),
      z: roundFitNumber(sphere.center.z)
    },
    cameraAspect: roundFitNumber(camera.aspect),
    cameraFov: roundFitNumber(camera.fov),
    subjectCount: Math.max(0, Math.round(toFiniteNumber(options.subjectCount, 0)))
  };
}

function effectiveFitPadding(padding, subjectCount) {
  const base = Math.max(1.01, toFiniteNumber(padding, DEFAULT_FIT_PADDING));
  const count = Math.max(0, Math.round(toFiniteNumber(subjectCount, 0)));
  return count > 0 && count <= SMALL_MODEL_MAX_FIT_SUBJECTS
    ? Math.max(base, SMALL_MODEL_FIT_PADDING)
    : base;
}

function fitBoxForContext(context) {
  if (!context?.diagramGroup) return new THREE.Box3();
  const box = new THREE.Box3();
  const seen = new Set();
  let hasClassLikeBounds = false;
  const includeObject = object => {
    if (!object || seen.has(object.uuid) || object.visible === false) return;
    seen.add(object.uuid);
    object.updateWorldMatrix?.(true, true);
    box.expandByObject(object);
    hasClassLikeBounds = true;
  };
  for (const object of modelRuntime.classById.values()) includeObject(object);
  // CSS2D labels have no Three.js geometry. Include their reserved footprint
  // and relationship routes so Fit View also contains text and outside lanes.
  context.diagramGroup.traverseVisible(object => {
    if (object.userData?.isHBDSLink) box.expandByObject(object);
    if (!object.isCSS2DObject) return;
    const attribute = object.userData?.labelKind === 'attribute';
    const link = object.element?.classList?.contains('link-label');
    if (!attribute && !link) return;
    const rendering = object.parent?.userData?.linkData?.rendering || {};
    const width = attribute ? (object.userData.maxWorldWidth ?? 2.25)
      : (object.userData.collisionSize?.width ?? Math.max(rendering.labelCollisionWidth || 0, String(object.userData?.text || '').length * 0.18 + 0.35));
    const height = attribute ? Math.max(0.16, object.userData.textHeight ?? (object.userData.gapY * 0.9 || 0.16)) : (object.userData.collisionSize?.height ?? 0.6);
    const labelBox = new THREE.Box3(
      new THREE.Vector3(attribute ? 0 : -width / 2, -height / 2, 0),
      new THREE.Vector3(attribute ? width : width / 2, height / 2, 0)
    ).applyMatrix4(object.matrixWorld);
    box.union(labelBox);
  });
  if (!hasClassLikeBounds) {
    context.diagramGroup.traverse(object => {
      if (object.userData?.isClassLike || object.userData?.isHbdsClass) includeObject(object);
    });
  }
  return hasClassLikeBounds && !box.isEmpty()
    ? box
    : new THREE.Box3().setFromObject(context.diagramGroup);
}

function fitSubjectCount(context) {
  let count = 0;
  for (const object of modelRuntime.classById.values()) {
    if (object && object.visible !== false) count += 1;
  }
  if (count > 0 || !context?.diagramGroup) return count;
  context.diagramGroup.traverse(object => {
    if ((object.userData?.isClassLike || object.userData?.isHbdsClass) && object.visible !== false) count += 1;
  });
  return count;
}

function normalizedCurrentFitForContext(context, storedFit) {
  if (!context?.diagramGroup || !context?.camera) return storedFit;
  const box = fitBoxForContext(context);
  if (box.isEmpty()) return storedFit;
  return calculateFitMetrics(box, context.camera, { padding: storedFit.padding || DEFAULT_FIT_PADDING, subjectCount: fitSubjectCount(context) });
}

export function getFitQualityMetrics(context) {
  if (!context?.camera || !context?.diagramGroup) return null;
  const box = fitBoxForContext(context);
  if (box.isEmpty()) return null;
  const size = box.getSize(new THREE.Vector3());
  const sphere = box.getBoundingSphere(new THREE.Sphere());
  const target = context.orbitControls?.target || sphere.center;
  const distance = Math.max(1e-6, context.camera.position.distanceTo(target));
  const fovR = context.camera.fov * Math.PI / 180;
  const visibleHeight = 2 * Math.tan(fovR / 2) * distance;
  const visibleWidth = visibleHeight * Math.max(context.camera.aspect || 1, 0.1);
  return {
    diagramWidth: roundFitNumber(size.x),
    diagramHeight: roundFitNumber(size.y),
    diagramDepth: roundFitNumber(size.z),
    visibleWidth: roundFitNumber(visibleWidth),
    visibleHeight: roundFitNumber(visibleHeight),
    subjectCount: fitSubjectCount(context),
    occupancyX: roundFitNumber(size.x / Math.max(visibleWidth, 1e-6)),
    occupancyY: roundFitNumber(size.y / Math.max(visibleHeight, 1e-6)),
    occupancy: roundFitNumber(Math.max(size.x / Math.max(visibleWidth, 1e-6), size.y / Math.max(visibleHeight, 1e-6))),
    centerOffsetX: roundFitNumber(Math.abs((target.x || 0) - sphere.center.x) / Math.max(visibleWidth, 1e-6)),
    centerOffsetY: roundFitNumber(Math.abs((target.y || 0) - sphere.center.y) / Math.max(visibleHeight, 1e-6)),
    distance: roundFitNumber(distance),
    center: {
      x: roundFitNumber(sphere.center.x),
      y: roundFitNumber(sphere.center.y),
      z: roundFitNumber(sphere.center.z)
    }
  };
}

function saveFitMetadata(fit) {
  if (!fit) return getLayoutSettings();
  return setLayoutSettings({ ...getLayoutSettings(), fit }, { applyContext: false });
}

function updateFitMetadataFromContext(context, options = {}) {
  if (!context?.diagramGroup || !context?.camera) return getLayoutSettings();
  const box = fitBoxForContext(context);
  if (box.isEmpty()) return getLayoutSettings();
  const fit = calculateFitMetrics(box, context.camera, { ...options, subjectCount: options.subjectCount ?? fitSubjectCount(context) });
  const center = context.orbitControls?.target
    ? context.orbitControls.target.clone()
    : box.getCenter(new THREE.Vector3());
  const cameraDistance = context.camera.position.distanceTo(center);
  fit.center = {
    x: roundFitNumber(center.x),
    y: roundFitNumber(center.y),
    z: roundFitNumber(center.z)
  };
  fit.distance = roundFitNumber(cameraDistance);
  fit.mode = SAVED_VIEW_FIT_MODE;
  fit.savedView = true;
  return saveFitMetadata(fit).fit;
}

function hasUsableFitSettings(fit) {
  return Boolean(fit && (fit.distance > 0 || fit.fitHeightDistance > 0 || fit.fitWidthDistance > 0));
}

export function isPointerOverInteractiveObject(event, context) {
  if (!context?.camera || !context?.diagramGroup || !context?.renderer?.domElement) return false;
  const rect = context.renderer.domElement.getBoundingClientRect();
  const pointer = new THREE.Vector2(
    ((event.clientX - rect.left) / rect.width) * 2 - 1,
    -((event.clientY - rect.top) / rect.height) * 2 + 1
  );
  const raycaster = new THREE.Raycaster();
  raycaster.setFromCamera(pointer, context.camera);
  const hits = raycaster.intersectObjects(context.diagramGroup.children, true);
  return hits.some(hit => hit.object?.parent?.userData?.isClassLike || hit.object?.userData?.isClassLike);
}

export function panCameraByScreenDelta(context, dx, dy) {
  if (!context?.camera || !context?.orbitControls || !context?.renderer?.domElement) return;
  const distance = context.camera.position.distanceTo(context.orbitControls.target);
  const fov = context.camera.fov * Math.PI / 180;
  const worldHeight = 2 * Math.tan(fov / 2) * distance;
  const worldWidth = worldHeight * context.camera.aspect;
  const dxWorld = -dx / context.renderer.domElement.clientWidth * worldWidth;
  const dyWorld = dy / context.renderer.domElement.clientHeight * worldHeight;
  context.camera.position.x += dxWorld;
  context.camera.position.y += dyWorld;
  context.orbitControls.target.x += dxWorld;
  context.orbitControls.target.y += dyWorld;
  context.orbitControls.update();
}

export function initModelOverview(context) {
  return initModelOverviewPanel(context, data);
}

export function updateModelOverview(context) {
  return updateModelOverviewPanel(context, data);
}

export function setupCanvasPanControls(context){
  const host = context?.css2DRenderer?.domElement || context?.renderer?.domElement;
  if (!host || !context?.camera) return;
  let isPanning = false;
  let lastX = 0;
  let lastY = 0;
  host.addEventListener('pointerdown', (event) => {
    if (event.button !== undefined && event.button !== 0) return;
    const is3D = document.getElementById('view-toggle')?.checked;
    const inOverviewPanel = event.target instanceof Element
      ? Boolean(event.target.closest('#model-overview'))
      : false;
    const editable = context.dragControls?.enabled;
    if (is3D || inOverviewPanel) return;
    if (editable && isPointerOverInteractiveObject(event, context)) return;
    event.preventDefault?.();
    isPanning = true;
    lastX = event.clientX;
    lastY = event.clientY;
    host.style.cursor = 'grabbing';
    host.setPointerCapture?.(event.pointerId);
  });
  host.addEventListener('pointermove', (event) => {
    if (!isPanning) return;
    const dx = event.clientX - lastX;
    const dy = event.clientY - lastY;
    lastX = event.clientX;
    lastY = event.clientY;
    panCameraByScreenDelta(context, dx, dy);
    context.renderOnce?.();
    updateModelOverview(context);
  });
  const stopPan = (event) => {
    if (!isPanning) return;
    isPanning = false;
    host.style.cursor = '';
    host.releasePointerCapture?.(event.pointerId);
  };
  host.addEventListener('pointerup', stopPan);
  host.addEventListener('pointercancel', stopPan);
}
function ensureSemanticCollections(model){
  model.metadata=model.metadata||{};
  model.metadata.semanticVersion=1;
  model.hypergraph=model.hypergraph||{};
  for(const key of ['object','objectLink','membership','inheritance']){
    if(!Array.isArray(model.hypergraph[key])) model.hypergraph[key]=[];
  }
  return model.hypergraph;
}
function removeSemanticDependenciesForClasses(model,classIds,removedClassLinkIds=new Set()){
  const hg=model?.hypergraph||{};
  const ids=new Set([...classIds].map(String));
  const linkIds=new Set([...removedClassLinkIds].map(String));
  const removedObjectIds=new Set(
    (Array.isArray(hg.object)?hg.object:[])
      .filter(item=>ids.has(String(item?.classId)))
      .map(item=>String(item.id))
  );
  if(Array.isArray(hg.object)) hg.object=hg.object.filter(item=>!ids.has(String(item?.classId)));
  if(Array.isArray(hg.objectLink)){
    hg.objectLink=hg.objectLink.filter(item=>
      !removedObjectIds.has(String(item?.sourceObjectId))
      && !removedObjectIds.has(String(item?.targetObjectId))
      && !linkIds.has(String(item?.classLinkId??item?.linkId))
    );
  }
  if(Array.isArray(hg.membership)){
    hg.membership=hg.membership.filter(item=>
      !ids.has(String(item?.classId??item?.memberClassId))
      && !ids.has(String(item?.hyperclassId))
    );
  }
  if(Array.isArray(hg.inheritance)){
    hg.inheritance=hg.inheritance.filter(item=>
      !ids.has(String(item?.subClassId))
      && !ids.has(String(item?.superClassId))
    );
  }
}
function removeObjectLinksForClassLinkIds(model,classLinkIds){
  const hg=model?.hypergraph||{};
  if(!Array.isArray(hg.objectLink)) return;
  const ids=new Set([...classLinkIds].map(String));
  hg.objectLink=hg.objectLink.filter(item=>!ids.has(String(item?.classLinkId??item?.linkId)));
}
export function commitDataChange(operationName, updater, options={}){ const before=clone(data); const result=updater(data); data=normalizeData(data); const v=validateData(data); if(!v.valid && options.rollbackOnError!==false){ data=before; throw new Error(`Invalid data after ${operationName}: ${v.errors.join('; ')}`);} if(options.refresh!==false) refreshSceneFromData(options.context); if(options.optimizeLayout===true) updateLayoutFromData(options.context); return result; }
export function setData(nextData, options={}){
  data=normalizeData(nextData);
  modelRuntime.optimizedLayout=false;
  const validation=validateData(data);
  if(!validation.valid) throw new Error(validation.errors.join('; '));
  // Arrange a newly loaded model before routing it. Routing obsolete saved
  // positions first can dominate load time on a dense or overlapping diagram.
  if(options.optimizeLayout===true && !data.metadata?.preserveLayout && !data.hypergraph?.metadata?.preserveLayout) {
    const algorithm=getLayoutSettings().algorithm;
    if(algorithm!=='none') { optimizeModelLayout(data,algorithm); modelRuntime.optimizedLayout=true; }
  }
  if(options.refresh!==false) refreshSceneFromData(options.context);
  applyDataMetadataToContext(options.context);
  return getData();
}
export function resetData(options={}){ return setData({metadata:{layout:DEFAULT_LAYOUT_SETTINGS,sceneSettings:DEFAULT_SCENE_SETTINGS,font:DEFAULT_FONT_SETTINGS},hypergraph:{class:[],link:[]}},options); }
export function readClass(id){return data.hypergraph.class.find(c=>c.id===id)||null;} export const readHyperclass=readClass;
export function createClass(input,options={}){ return commitDataChange('createClass',d=>{ const c=createClassData(input); d.hypergraph.class.push(c); if(c.parentClassId) addChildToHyperclass(c.parentClassId,c.id,{...options,refresh:false,saveHistory:false}); return c;},options); }
export function updateClass(id,patch,options={}){ return commitDataChange('updateClass',d=>{ const i=d.hypergraph.class.findIndex(c=>c.id===id&&c.type!=='hyperclass'); if(i<0) throw new Error('class not found'); d.hypergraph.class[i]=updateClassData(d.hypergraph.class[i],patch); return d.hypergraph.class[i];},options); }
export function deleteLinksForNode(id,options={}){ return commitDataChange('deleteLinksForNode',d=>{ const removedIds=new Set(d.hypergraph.link.filter(l=>l.sourceClassId===id||l.targetClassId===id).map(l=>l.id)); d.hypergraph.link=d.hypergraph.link.filter(l=>l.sourceClassId!==id&&l.targetClassId!==id); removeObjectLinksForClassLinkIds(d,removedIds);},options); }
export function deleteClass(id,options={}){ return commitDataChange('deleteClass',d=>{ const node=d.hypergraph.class.find(c=>c.id===id); if(!node) return false; const removedLinkIds=new Set(d.hypergraph.link.filter(l=>l.sourceClassId===id||l.targetClassId===id).map(l=>l.id)); d.hypergraph.class=d.hypergraph.class.filter(c=>c.id!==id); d.hypergraph.class.filter(c=>c.type==='hyperclass').forEach(h=>h.children=removeChildData(h,id).children); d.hypergraph.link=d.hypergraph.link.filter(l=>l.sourceClassId!==id&&l.targetClassId!==id); removeSemanticDependenciesForClasses(d,new Set([id]),removedLinkIds); return true;},options); }
export function createHyperclass(input,options={}){ return commitDataChange('createHyperclass',d=>{ const h=createHyperclassData(input); d.hypergraph.class.push(h); if(h.parentClassId) addChildToHyperclass(h.parentClassId,h.id,{...options,refresh:false,saveHistory:false}); return h;},options); }
export function updateHyperclass(id,patch,options={}){ return commitDataChange('updateHyperclass',d=>{ const i=d.hypergraph.class.findIndex(c=>c.id===id&&c.type==='hyperclass'); if(i<0) throw new Error('hyperclass not found'); d.hypergraph.class[i]=updateHyperclassData(d.hypergraph.class[i],patch); return d.hypergraph.class[i];},options); }
export function deleteHyperclass(id,options={cascade:true}){ return commitDataChange('deleteHyperclass',d=>{ const ids=new Set([id]); if(options.cascade!==false){ let changed=true; while(changed){changed=false; for(const c of d.hypergraph.class){ if(c.parentClassId&&ids.has(c.parentClassId)&&!ids.has(c.id)){ids.add(c.id);changed=true;}} } d.hypergraph.class=d.hypergraph.class.filter(c=>!ids.has(c.id)); } else d.hypergraph.class=d.hypergraph.class.filter(c=>c.id!==id).map(c=>c.parentClassId===id?{...c,parentClassId:null}:c); const removedLinkIds=new Set(d.hypergraph.link.filter(l=>ids.has(l.sourceClassId)||ids.has(l.targetClassId)).map(l=>l.id)); d.hypergraph.link=d.hypergraph.link.filter(l=>!ids.has(l.sourceClassId)&&!ids.has(l.targetClassId)); d.hypergraph.class.filter(c=>c.type==='hyperclass').forEach(h=>h.children=(h.children||[]).filter(cid=>!ids.has(cid))); removeSemanticDependenciesForClasses(d,ids,removedLinkIds); return true;},options); }
export function addChildToHyperclass(parentId,childId,options={}){ return commitDataChange('addChild',d=>{ const p=d.hypergraph.class.find(c=>c.id===parentId&&c.type==='hyperclass'); const c=d.hypergraph.class.find(c=>c.id===childId); if(!p||!c) throw new Error('invalid parent/child'); p.children=addChildData(p,childId).children; c.parentClassId=parentId; },options);}
export function removeChildFromHyperclass(parentId,childId,options={}){ return commitDataChange('removeChild',d=>{ const p=d.hypergraph.class.find(c=>c.id===parentId&&c.type==='hyperclass'); const c=d.hypergraph.class.find(c=>c.id===childId); if(!p||!c) return false; p.children=removeChildData(p,childId).children; if(c.parentClassId===parentId) c.parentClassId=null; return true;},options);}
export const moveChildToHyperclass=(cid,pid,options={})=>commitDataChange('moveChild',d=>{const c=d.hypergraph.class.find(n=>n.id===cid); if(!c) throw new Error('child not found'); d.hypergraph.class.filter(n=>n.type==='hyperclass').forEach(h=>h.children=(h.children||[]).filter(x=>x!==cid)); if(pid){const p=d.hypergraph.class.find(n=>n.id===pid&&n.type==='hyperclass'); if(!p) throw new Error('parent not hyperclass'); p.children.push(cid); c.parentClassId=pid;} else c.parentClassId=null;},options);
export function readAttributes(ownerId){return readClass(ownerId)?.attributes||[];}
export function createAttribute(ownerId,attributeInput,options={}){ return commitDataChange('createAttribute',d=>{ const o=d.hypergraph.class.find(c=>c.id===ownerId); if(!o) throw new Error('owner not found'); o.attributes=o.attributes||[]; if(o.attributes.length&&typeof o.attributes[0]==='string') o.attributes.push(attributeInput?.name||String(attributeInput)); else o.attributes.push(typeof attributeInput==='string'?attributeInput:{id:attributeInput?.id||nextId('att'),name:attributeInput?.name||'attribute'}); },options);}
export const updateAttribute=(ownerId,key,patch,options={})=>commitDataChange('updateAttribute',d=>{const o=d.hypergraph.class.find(c=>c.id===ownerId); if(!o) throw new Error('owner not found'); const i=typeof key==='number'?key:o.attributes.findIndex(a=>typeof a==='string'?a===key:a.name===key||a.id===key); if(i<0) throw new Error('attribute not found'); const current=o.attributes[i]; if(typeof current==='string'){ if(patch&&typeof patch==='object'){ const keys=Object.keys(patch).filter(k=>k!=='name'); o.attributes[i]=keys.length?{...patch,name:patch.name??current}:{name:patch.name??current}; } else o.attributes[i]=patch?.name||patch; } else o.attributes[i]={...current,...(typeof patch==='string'?{name:patch}:patch)};},options);
export const deleteAttribute=(ownerId,key,options={})=>commitDataChange('deleteAttribute',d=>{const o=d.hypergraph.class.find(c=>c.id===ownerId); if(!o) throw new Error('owner not found'); const i=typeof key==='number'?key:o.attributes.findIndex(a=>typeof a==='string'?a===key:a.name===key||a.id===key); if(i>=0){const attributeId=typeof o.attributes[i]==='object'?o.attributes[i]?.id:null; o.attributes.splice(i,1); if(attributeId&&Array.isArray(d.hypergraph.object)){for(const item of d.hypergraph.object){if(Array.isArray(item.attributeValues)) item.attributeValues=item.attributeValues.filter(value=>value?.attributeId!==attributeId);}}}},options);
export const readLink=(idOrPred)=>typeof idOrPred==='function'?data.hypergraph.link.find(idOrPred)||null:data.hypergraph.link.find(l=>l.id===idOrPred)||null;
export const createLink=(input,options={})=>commitDataChange('createLink',d=>{const l=createLinkData(input); const byId=new Map(d.hypergraph.class.map(c=>[c.id,c])); const v=validateLinkData(l,byId); if(!v.valid) throw new Error(v.errors.join('; ')); d.hypergraph.link.push(l); return l;},options);
export const updateLink=(idOrPred,patch,options={})=>commitDataChange('updateLink',d=>{const i=d.hypergraph.link.findIndex(l=>typeof idOrPred==='function'?idOrPred(l):l.id===idOrPred); if(i<0) throw new Error('link not found'); d.hypergraph.link[i]=updateLinkData(d.hypergraph.link[i],patch);},options);
export const deleteLink=(idOrPred,options={})=>commitDataChange('deleteLink',d=>{const shouldDelete=l=>typeof idOrPred==='function'?idOrPred(l):l.id===idOrPred||(idOrPred?.sourceClassId===l.sourceClassId&&idOrPred?.targetClassId===l.targetClassId); const removedIds=new Set(d.hypergraph.link.filter(shouldDelete).map(l=>l.id)); d.hypergraph.link=d.hypergraph.link.filter(l=>!shouldDelete(l)); removeObjectLinksForClassLinkIds(d,removedIds);},options);

export const readObject=id=>Array.isArray(data.hypergraph.object)?data.hypergraph.object.find(item=>item.id===id)||null:null;
export function createObject(input={},options={}){return commitDataChange('createObject',d=>{const hg=ensureSemanticCollections(d); const item=normalizeObjectData({...input,id:input.id||nextId('object')}); hg.object.push(item); return item;},options);}
export function updateObject(id,patch={},options={}){return commitDataChange('updateObject',d=>{const hg=ensureSemanticCollections(d); const index=hg.object.findIndex(item=>item.id===id); if(index<0) throw new Error('object not found'); hg.object[index]=normalizeObjectData({...hg.object[index],...patch,id}); return hg.object[index];},options);}
export function deleteObject(id,options={}){return commitDataChange('deleteObject',d=>{const hg=ensureSemanticCollections(d); const before=hg.object.length; hg.object=hg.object.filter(item=>item.id!==id); hg.objectLink=hg.objectLink.filter(item=>item.sourceObjectId!==id&&item.targetObjectId!==id); return hg.object.length!==before;},options);}
export const readObjectLink=id=>Array.isArray(data.hypergraph.objectLink)?data.hypergraph.objectLink.find(item=>item.id===id)||null:null;
export function createObjectLink(input={},options={}){return commitDataChange('createObjectLink',d=>{const hg=ensureSemanticCollections(d); const item=normalizeObjectLinkData({...input,id:input.id||nextId('object_link')}); hg.objectLink.push(item); return item;},options);}
export function updateObjectLink(id,patch={},options={}){return commitDataChange('updateObjectLink',d=>{const hg=ensureSemanticCollections(d); const index=hg.objectLink.findIndex(item=>item.id===id); if(index<0) throw new Error('object link not found'); hg.objectLink[index]=normalizeObjectLinkData({...hg.objectLink[index],...patch,id}); return hg.objectLink[index];},options);}
export function deleteObjectLink(id,options={}){return commitDataChange('deleteObjectLink',d=>{const hg=ensureSemanticCollections(d); const before=hg.objectLink.length; hg.objectLink=hg.objectLink.filter(item=>item.id!==id); return hg.objectLink.length!==before;},options);}
export const readMembership=id=>Array.isArray(data.hypergraph.membership)?data.hypergraph.membership.find(item=>item.id===id)||null:null;
export function createMembership(input={},options={}){return commitDataChange('createMembership',d=>{const hg=ensureSemanticCollections(d); const item=normalizeMembershipData({...input,id:input.id||nextId('membership')}); hg.membership.push(item); return item;},options);}
export function updateMembership(id,patch={},options={}){return commitDataChange('updateMembership',d=>{const hg=ensureSemanticCollections(d); const index=hg.membership.findIndex(item=>item.id===id); if(index<0) throw new Error('membership not found'); hg.membership[index]=normalizeMembershipData({...hg.membership[index],...patch,id}); return hg.membership[index];},options);}
export function deleteMembership(id,options={}){return commitDataChange('deleteMembership',d=>{const hg=ensureSemanticCollections(d); const before=hg.membership.length; hg.membership=hg.membership.filter(item=>item.id!==id); return hg.membership.length!==before;},options);}
export const readInheritance=id=>Array.isArray(data.hypergraph.inheritance)?data.hypergraph.inheritance.find(item=>item.id===id)||null:null;
export function createInheritance(input={},options={}){return commitDataChange('createInheritance',d=>{const hg=ensureSemanticCollections(d); const item=normalizeInheritanceData({...input,id:input.id||nextId('inheritance')}); hg.inheritance.push(item); return item;},options);}
export function updateInheritance(id,patch={},options={}){return commitDataChange('updateInheritance',d=>{const hg=ensureSemanticCollections(d); const index=hg.inheritance.findIndex(item=>item.id===id); if(index<0) throw new Error('inheritance not found'); hg.inheritance[index]=normalizeInheritanceData({...hg.inheritance[index],...patch,id}); return hg.inheritance[index];},options);}
export function deleteInheritance(id,options={}){return commitDataChange('deleteInheritance',d=>{const hg=ensureSemanticCollections(d); const before=hg.inheritance.length; hg.inheritance=hg.inheritance.filter(item=>item.id!==id); return hg.inheritance.length!==before;},options);}
export async function loadModelData(modelName, options={}){
  const value=String(modelName||'').trim();
  const allowedBasePath=options.allowedBasePath==null?null:normalizeModelDirectoryPath(options.allowedBasePath==='models/'?PRODUCTION_ROOT:options.allowedBasePath);
  const defaultBasePath=normalizeModelDirectoryPath(options.defaultBasePath ?? allowedBasePath ?? PRODUCTION_ROOT);
  const resourcePath=normalizeModelResourcePath(value,defaultBasePath);
  if(allowedBasePath && !resourcePath.startsWith(allowedBasePath)){
    throw new Error(`Model path "${value}" is outside ${allowedBasePath}`);
  }
  return loadJsonResource(withCacheBust(`./${resourcePath}`),`Model not found: ${value}`);
}
export async function listAvailableModels(options=PRODUCTION_MANIFEST, maybeModelsPath){
  const config=typeof options==='string'
    ? { manifestPath:options, modelsPath:maybeModelsPath ?? PRODUCTION_ROOT }
    : (options||{});
  const modelsPath=normalizeModelDirectoryPath(config.modelsPath === 'models/' ? PRODUCTION_ROOT : config.modelsPath ?? PRODUCTION_ROOT);
  const manifestPath=modelsPath===PRODUCTION_ROOT ? PRODUCTION_MANIFEST : config.manifestPath ?? `${modelsPath}test_models_manifest.json`;
  const hiddenValues=config.hiddenValues ?? ([]);
  const hiddenSet=new Set(hiddenValues.map(value=>canonicalModelValue(value,modelsPath)));
  const manifestItems=await loadModelManifestItems(manifestPath,modelsPath);
  const discoveredItems=modelsPath===PRODUCTION_ROOT || config.discover === false ? [] : await discoverModelDirectoryItems(modelsPath);
  return mergeModelItems({ hiddenValues:hiddenSet, defaultBasePath:modelsPath },manifestItems,discoveredItems);
}

async function loadModelManifestItems(manifestPath,defaultBasePath=PRODUCTION_ROOT){
  try {
    const manifest=await loadJsonResource(withCacheBust(`./${manifestPath}`),`manifest not found: ${manifestPath}`);
    const items=defaultBasePath===PRODUCTION_ROOT ? structureRegistryEntries(manifest) : Array.isArray(manifest?.models)?manifest.models:[];
    return items.filter(Boolean).map(item=>({
      value:normalizeModelResourcePath(item.value||item.path||item.id||'',defaultBasePath),
      label:item.label||item.name||item.value||'',
      description:item.description||'',
      tags:Array.isArray(item.tags)?item.tags:[]
    })).filter(item=>item.value);
  } catch (error) {
    if(defaultBasePath===PRODUCTION_ROOT) throw error;
    return [];
  }
}

async function discoverModelDirectoryItems(modelsPath){
  try {
    const normalizedPath=normalizeModelDirectoryPath(modelsPath);
    const text=await loadTextResource(withCacheBust(`./${normalizedPath}`));
    return extractModelFilesFromDirectoryHtml(text,normalizedPath).map(fileName=>({
      value:`${normalizedPath}${fileName}`,
      label:labelFromModelFile(fileName),
      description:`Model file: ${fileName}`,
      tags:['model']
    }));
  } catch {
    return [];
  }
}

function extractModelFilesFromDirectoryHtml(html,modelsPath){
  const files=new Set();
  const collect=href=>{
    try {
      const base=new URL(`./${modelsPath}`, globalThis.location?.href || import.meta.url);
      const url=new URL(href,base);
      const fileName=decodeURIComponent(url.pathname.split('/').pop()||'');
      if(/\.json$/i.test(fileName) && !/manifest\.json$/i.test(fileName)) files.add(fileName);
    } catch {}
  };

  if(typeof DOMParser!=='undefined'){
    const doc=new DOMParser().parseFromString(html,'text/html');
    doc.querySelectorAll('a[href]').forEach(link=>collect(link.getAttribute('href')));
  }
  for(const match of html.matchAll(/href=["']([^"']+\.json)["']/gi)) collect(match[1]);
  return [...files].sort((a,b)=>a.localeCompare(b,undefined,{sensitivity:'base'}));
}

function mergeModelItems(options={},...groups){
  if(Array.isArray(options)){
    groups=[options,...groups];
    options={};
  }
  const hiddenValues=options.hiddenValues || HIDDEN_MODEL_VALUES;
  const defaultBasePath=normalizeModelDirectoryPath(options.defaultBasePath ?? PRODUCTION_ROOT);
  const byKey=new Map();
  for(const group of groups){
    for(const item of group){
      const key=canonicalModelValue(item.value,defaultBasePath);
      if(!key || hiddenValues.has(key) || byKey.has(key)) continue;
      byKey.set(key,item);
    }
  }
  return [...byKey.values()];
}

function normalizeModelDirectoryPath(path){
  const clean=String(path||PRODUCTION_ROOT).trim().replace(/\\/g,'/').replace(/^\.\//,'').replace(/^\/+/,'');
  if(!clean) return PRODUCTION_ROOT;
  return clean.endsWith('/')?clean:`${clean}/`;
}

function normalizeModelResourcePath(value,defaultBasePath=PRODUCTION_ROOT){
  const basePath=normalizeModelDirectoryPath(defaultBasePath);
  const clean=String(value||'').trim().replace(/\\/g,'/').replace(/^\.\//,'').replace(/^\/+/,'');
  if(!clean) return '';
  if(clean.split('/').includes('..')) throw new Error(`Unsupported model path: ${value}`);
  if(basePath===PRODUCTION_ROOT) return productionModelPath(clean);
  if(clean.includes('/') || /\.json$/i.test(clean)) return /\.json$/i.test(clean)?clean:`${clean}.json`;
  return `${basePath}${clean.replace(/\.json$/i,'')}.json`;
}

function canonicalModelValue(value,defaultBasePath=PRODUCTION_ROOT){
  return normalizeModelResourcePath(value,defaultBasePath).toLowerCase();
}

function labelFromModelFile(fileName){
  return String(fileName||'')
    .replace(/\.json$/i,'')
    .replace(/[_-]+/g,' ')
    .replace(/\s+/g,' ')
    .trim()
    .replace(/\b\w/g,char=>char.toUpperCase());
}
function withCacheBust(path){
  const separator=String(path).includes('?')?'&':'?';
  return `${path}${separator}v=${Date.now()}`;
}
async function loadJsonResource(path,message){
  try {
    return JSON.parse(await loadTextResource(path));
  } catch (error) {
    throw new Error(message || error?.message || String(error));
  }
}
async function loadTextResource(path){
  if(typeof fetch==='function'){
    const response=await fetch(path);
    if(!response.ok) throw new Error(`Request failed: ${path}`);
    return response.text();
  }
  if(typeof XMLHttpRequest==='function'){
    return new Promise((resolve,reject)=>{
      const request=new XMLHttpRequest();
      request.open('GET',path,true);
      request.onload=()=>request.status>=200&&request.status<300?resolve(request.responseText):reject(new Error(`Request failed: ${path}`));
      request.onerror=()=>reject(new Error(`Request failed: ${path}`));
      request.send();
    });
  }
  throw new Error('No browser request API available');
}
export async function loadAndRenderScene(modelName, context, options={}){
  const isCurrent=typeof options.isCurrent==='function'?options.isCurrent:null;
  const raw=await loadModelData(modelName,options);
  if(isCurrent && !isCurrent()) return null;
  setData(raw,{context,refresh:true,optimizeLayout:options.optimizeLayout});
  const loaded=getData();
  const layoutAlgorithm=loaded?.metadata?.layout?.algorithm || 'none';
  if(options.autoApplyLayout!==false && layoutAlgorithm!=='none' && modelNeedsLayoutPlacement(loaded)){
    if(isCurrent && !isCurrent()) return null;
    await optimizeAndRefreshLayout(context,{ algorithm:layoutAlgorithm });
  }
  if(isCurrent && !isCurrent()) return null;
  applyFitMetadataToContext(context,{ updateOverview:true, preserveMetadata:true });
  return getData();
}

export function modelNeedsLayoutPlacement(model){
  const nodes=Array.isArray(model?.hypergraph?.class)?model.hypergraph.class:[];
  if(!nodes.length) return false;
  return nodes.some(node=>{
    const p=node?.position;
    return !p || !Number.isFinite(Number(p.x)) || !Number.isFinite(Number(p.y));
  });
}
export function prepareSceneSnapshot(context, options={}){ if(options.updateFitMetadata!==false) updateFitMetadataFromContext(context,options); return getData(); }
export function saveScene(context, options={}){ const snapshot=prepareSceneSnapshot(context,options); const blob=new Blob([JSON.stringify(snapshot,null,2)],{type:'application/json'}); const url=URL.createObjectURL(blob); const a=document.createElement('a'); a.href=url; a.download=options.fileName||'hbds_saved_model.json'; a.click(); URL.revokeObjectURL(url); return snapshot; }
export async function optimizeAndRefreshLayout(context, options={}){
  const algorithm=normalizeLayoutAlgorithm(options.algorithm||getLayoutSettings().algorithm);
  setLayoutSettings({ ...getLayoutSettings(), algorithm }, { applyContext:false });
  applyDataMetadataToContext(context);
  if(algorithm==='none'){
    updateLayoutFromData(context,options);
    return { algorithm, skipped:true };
  }
  optimizeModelLayout(data,algorithm);
  modelRuntime.optimizedLayout=true;
  refreshSceneFromData(context);
  // A refresh already calculates routes and label scales. Avoid performing
  // the more expensive separated search twice for one user action.
  if(!getLayoutSettings().separateLinks) updateLayoutFromData(context,options);
  return { algorithm };
}
