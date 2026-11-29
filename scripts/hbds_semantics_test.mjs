import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const modulePath = new URL('../js/hbds_semantics.js', import.meta.url);
const source = readFileSync(modulePath, 'utf8');
const moduleUrl = `data:text/javascript;base64,${Buffer.from(source).toString('base64')}`;
const semantics = await import(moduleUrl);

const pureV1 = {
  metadata: { name: 'V1 model' },
  hypergraph: {
    class: [{ id: 'v1_class', attributes: [] }],
    link: []
  }
};
assert.deepEqual(semantics.normalizeSemanticModel(pureV1), pureV1);
assert.equal(Object.hasOwn(semantics.normalizeSemanticModel(pureV1).hypergraph, 'object'), false);
assert.deepEqual(semantics.validateSemanticModel(pureV1), { valid: true, errors: [], warnings: [] });

const model = {
  metadata: { name: 'Semantic model', semanticVersion: 1 },
  hypergraph: {
    class: [
      {
        id: 'hc_asset',
        name: 'Asset',
        type: 'hyperclass',
        attributes: [{ id: 'attr_visual_only', name: 'visual only' }],
        children: ['satellite']
      },
      {
        id: 'hc_operational',
        name: 'Operational',
        type: 'hyperclass',
        attributes: [],
        children: []
      },
      {
        id: 'hc_space',
        name: 'Space',
        type: 'hyperclass',
        attributes: [],
        children: []
      },
      {
        id: 'base_a',
        name: 'Base A',
        type: 'roundedRectangle',
        attributes: [{ id: 'attr_a', name: 'A' }]
      },
      {
        id: 'base_b',
        name: 'Base B',
        type: 'roundedRectangle',
        attributes: [{ id: 'attr_b', name: 'B' }]
      },
      {
        id: 'satellite',
        name: 'Satellite',
        type: 'roundedRectangle',
        parentClassId: 'hc_asset',
        attributes: [{ id: 'attr_satellite', name: 'Satellite value' }]
      },
      {
        id: 'ground_site',
        name: 'Ground Site',
        type: 'roundedRectangle',
        attributes: [{ id: 'attr_site', name: 'Site value' }]
      }
    ],
    link: [
      {
        id: 'link_base_to_site',
        sourceClassId: 'base_a',
        targetClassId: 'ground_site',
        allowSelfLink: false
      },
      {
        id: 'link_operational_to_site',
        sourceClassId: 'hc_operational',
        targetClassId: 'ground_site',
        allowSelfLink: false
      },
      {
        id: 'link_visual_to_site',
        sourceClassId: 'hc_asset',
        targetClassId: 'ground_site',
        allowSelfLink: false
      }
    ],
    inheritance: [
      { id: 'inherit_satellite_a', subClassId: 'satellite', superClassId: 'base_a' },
      { id: 'inherit_satellite_b', subClassId: 'satellite', superClassId: 'base_b' }
    ],
    membership: [
      { id: 'membership_base_operational', classId: 'base_a', hyperclassId: 'hc_operational' },
      { id: 'membership_satellite_space', classId: 'satellite', hyperclassId: 'hc_space' },
      { id: 'membership_operational_space', classId: 'hc_operational', hyperclassId: 'hc_space' }
    ],
    object: [
      {
        id: 'satellite_1',
        classId: 'satellite',
        name: 'Satellite 1',
        attributeValues: [
          { attributeId: 'attr_a', value: 'inherited A' },
          { attributeId: 'attr_b', value: 'inherited B' },
          { attributeId: 'attr_satellite', value: 'direct' }
        ]
      },
      {
        id: 'site_1',
        classId: 'ground_site',
        attributeValues: [{ attributeId: 'attr_site', value: 'site' }]
      }
    ],
    objectLink: [
      {
        id: 'object_link_inherited',
        classLinkId: 'link_base_to_site',
        sourceObjectId: 'satellite_1',
        targetObjectId: 'site_1'
      },
      {
        id: 'object_link_membership',
        classLinkId: 'link_operational_to_site',
        sourceObjectId: 'satellite_1',
        targetObjectId: 'site_1'
      }
    ]
  }
};

const normalized = semantics.normalizeSemanticModel(model);
assert.notEqual(normalized, model);
assert.deepEqual(semantics.getClassAncestors(normalized, 'satellite'), ['base_a', 'base_b']);
assert.deepEqual(
  semantics.getEffectiveClassAttributes(normalized, 'satellite').map(attribute => attribute.id),
  ['attr_a', 'attr_b', 'attr_satellite']
);
assert.equal(
  semantics.getEffectiveClassAttributes(normalized, 'satellite').find(attribute => attribute.id === 'attr_a').inherited,
  true
);
assert.equal(
  semantics.getEffectiveClassAttributes(normalized, 'satellite').some(attribute => attribute.id === 'attr_visual_only'),
  false,
  'visual containment must not provide inherited attributes'
);

const membershipDetails = semantics.getEffectiveClassMemberships(normalized, 'satellite');
assert.deepEqual(
  membershipDetails.map(detail => detail.hyperclassId),
  ['hc_operational', 'hc_space']
);
assert.equal(membershipDetails.find(detail => detail.hyperclassId === 'hc_operational').inherited, true);
assert.equal(membershipDetails.find(detail => detail.hyperclassId === 'hc_space').direct, true);
assert.equal(membershipDetails.find(detail => detail.hyperclassId === 'hc_space').transitive, true);
assert.equal(
  membershipDetails.some(detail => detail.hyperclassId === 'hc_asset'),
  false,
  'parentClassId must not imply semantic membership'
);

const effectiveLinks = semantics.getEffectiveClassLinks(normalized, 'satellite');
assert.deepEqual(effectiveLinks.map(link => link.id), ['link_base_to_site', 'link_operational_to_site']);
assert.equal(effectiveLinks[0].effectiveRoles[0].via, 'inheritance');
assert.equal(effectiveLinks[1].effectiveRoles[0].via, 'membership');
assert.equal(semantics.validateSemanticModel(normalized).valid, true);

const aliasModel = semantics.normalizeSemanticModel({
  metadata: { semanticsVersion: '1' },
  hypergraph: {
    class: model.hypergraph.class,
    link: model.hypergraph.link,
    object: [{
      id: 'alias_object',
      class: 'satellite',
      attributes: { attr_a: 1 }
    }],
    objectLink: [{
      id: 'alias_object_link',
      linkId: 'link_base_to_site',
      source: 'alias_object',
      target: 'alias_object'
    }],
    membership: [{ id: 'alias_membership', memberClassId: 'satellite', groupId: 'hc_space' }],
    inheritance: [{ id: 'alias_inheritance', subclassId: 'satellite', superclassId: 'base_a' }]
  }
});
assert.equal(aliasModel.metadata.semanticVersion, 1);
assert.deepEqual(aliasModel.hypergraph.object[0].attributeValues, [{ attributeId: 'attr_a', value: 1 }]);
assert.equal(aliasModel.hypergraph.objectLink[0].classLinkId, 'link_base_to_site');
assert.equal(aliasModel.hypergraph.membership[0].classId, 'satellite');
assert.equal(aliasModel.hypergraph.inheritance[0].superClassId, 'base_a');

const visualMembershipOnly = structuredClone(model);
visualMembershipOnly.hypergraph.membership = visualMembershipOnly.hypergraph.membership
  .filter(membership => membership.hyperclassId !== 'hc_operational');
visualMembershipOnly.hypergraph.objectLink = [{
  id: 'visual_membership_is_not_semantic',
  classLinkId: 'link_visual_to_site',
  sourceObjectId: 'satellite_1',
  targetObjectId: 'site_1'
}];
const visualValidation = semantics.validateSemanticModel(visualMembershipOnly);
assert.equal(visualValidation.valid, false);
assert.ok(visualValidation.errors.some(error => error.includes('incompatible with hc_asset')));

const invalid = structuredClone(model);
invalid.hypergraph.inheritance.push({
  id: 'inherit_cycle',
  subClassId: 'base_a',
  superClassId: 'satellite'
});
invalid.hypergraph.object[0].attributeValues.push({ attributeId: 'attr_site', value: 'wrong class' });
invalid.hypergraph.objectLink.push({
  id: 'object_link_missing',
  classLinkId: 'missing_link',
  sourceObjectId: 'satellite_1',
  targetObjectId: 'missing_object'
});
const invalidValidation = semantics.validateSemanticModel(invalid);
assert.equal(invalidValidation.valid, false);
assert.ok(invalidValidation.errors.some(error => error.includes('inheritance cycle detected')));
assert.ok(invalidValidation.errors.some(error => error.includes('attr_site is not effective')));
assert.ok(invalidValidation.errors.some(error => error.includes('classLinkId must reference')));
assert.ok(invalidValidation.errors.some(error => error.includes('targetObjectId must reference')));

const duplicate = structuredClone(model);
duplicate.hypergraph.object.push({ id: 'satellite', classId: 'satellite', attributeValues: [] });
const duplicateValidation = semantics.validateSemanticModel(duplicate);
assert.equal(duplicateValidation.valid, false);
assert.ok(duplicateValidation.errors.some(error => error.includes('duplicate model id satellite')));

const unsupportedVersion = structuredClone(model);
unsupportedVersion.metadata.semanticVersion = 2;
assert.equal(semantics.validateSemanticModel(unsupportedVersion).valid, false);

const hyperattributes = structuredClone(model);
const hypergraph = hyperattributes.hypergraph;
hypergraph.class.find(node => node.id === 'hc_operational').attributes = [
  { id: 'attr_operation', name: 'operation', type: 'string' }
];
hypergraph.class.find(node => node.id === 'hc_space').attributes = [
  { id: 'attr_epoch', name: 'epoch', type: 'number' }
];
hypergraph.class.push(
  { id: 'hc_tracked', type: 'hyperclass', attributes: [{ id: 'attr_tracking', name: 'tracking', type: 'string' }] },
  { id: 'hc_location', type: 'hyperclass', attributes: [] }
);
hypergraph.membership.push(
  { id: 'membership_second_base_operational', classId: 'base_b', hyperclassId: 'hc_operational' },
  { id: 'membership_satellite_tracked', classId: 'satellite', hyperclassId: 'hc_tracked' },
  { id: 'membership_site_location', classId: 'ground_site', hyperclassId: 'hc_location' }
);
hypergraph.link.push({
  id: 'hyperlink_space_location', sourceClassId: 'hc_space', targetClassId: 'hc_location'
});
hypergraph.object[0].attributeValues.push(
  { attributeId: 'attr_operation', value: 'telemetry' },
  { attributeId: 'attr_epoch', value: 123 },
  { attributeId: 'attr_tracking', value: 'tracked' }
);
hypergraph.objectLink.push({
  id: 'object_hyperlink', classLinkId: 'hyperlink_space_location',
  sourceObjectId: 'satellite_1', targetObjectId: 'site_1'
});
const originalHyperattributes = structuredClone(hyperattributes);
const effectiveAttributes = semantics.getEffectiveClassAttributes(hyperattributes, 'satellite');
assert.deepEqual(effectiveAttributes.map(attribute => attribute.id), [
  'attr_operation', 'attr_epoch', 'attr_tracking', 'attr_a', 'attr_b', 'attr_satellite'
]);
for (const [attributeId, ownerId] of [['attr_operation', 'hc_operational'], ['attr_epoch', 'hc_space'], ['attr_tracking', 'hc_tracked']]) {
  const attribute = effectiveAttributes.find(item => item.id === attributeId);
  assert.equal(attribute.inherited, true);
  assert.equal(attribute.membershipBased, true);
  assert.equal(attribute.declaredOnClassId, ownerId);
  assert.equal(attribute.declaredOnHyperclassId, ownerId);
}
assert.equal(effectiveAttributes.find(attribute => attribute.id === 'attr_a').membershipBased, false);
assert.equal(effectiveAttributes.filter(attribute => attribute.id === 'attr_epoch').length, 1,
  'a shared hyperattribute reached through several membership paths has one identity');
assert.equal(effectiveAttributes.some(attribute => attribute.id === 'attr_visual_only'), false);
assert.deepEqual(semantics.getEffectiveClassAttributes(hyperattributes, 'missing'), []);
const nestedHyperattributes = semantics.getEffectiveClassAttributes(hyperattributes, 'hc_operational');
assert.equal(nestedHyperattributes.find(attribute => attribute.id === 'attr_epoch').inherited, true);
assert.equal(nestedHyperattributes.find(attribute => attribute.id === 'attr_operation').inherited, false);
assert.equal(semantics.validateSemanticModel(hyperattributes).valid, true,
  'object values and object links may reference hyperclass definitions through explicit membership');
for (const [classId, expectedRole] of [['satellite', 'source'], ['ground_site', 'target']]) {
  const link = semantics.getEffectiveClassLinks(hyperattributes, classId).find(item => item.id === 'hyperlink_space_location');
  assert.equal(link.membershipBased, true);
  assert.equal(link.effectiveRoles[0].role, expectedRole);
  assert.equal(link.effectiveRoles[0].via, 'membership');
}
assert.deepEqual(hyperattributes, originalHyperattributes,
  'effective views must not materialize inherited declarations or object relationships');

const transitiveOnly = structuredClone(hyperattributes);
transitiveOnly.hypergraph.membership = transitiveOnly.hypergraph.membership.filter(item => item.id !== 'membership_satellite_space');
assert.ok(semantics.getEffectiveClassAttributes(transitiveOnly, 'satellite').some(attribute => attribute.id === 'attr_epoch'),
  'membership inherited from a regular superclass must traverse nested hyperclasses');
assert.equal(semantics.validateSemanticModel(transitiveOnly).valid, true);

const noSemanticMembers = structuredClone(hyperattributes);
noSemanticMembers.hypergraph.membership = [];
assert.equal(semantics.getEffectiveClassAttributes(noSemanticMembers, 'satellite').some(attribute => attribute.id === 'attr_epoch'), false);
assert.ok(semantics.validateSemanticModel(noSemanticMembers).errors.some(error => error.includes('attr_epoch is not effective')));
const cyclicMembership = structuredClone(hyperattributes);
cyclicMembership.hypergraph.membership.push({ id: 'membership_cycle', classId: 'hc_space', hyperclassId: 'hc_operational' });
assert.ok(semantics.validateSemanticModel(cyclicMembership).errors.some(error => error.includes('membership cycle detected')));

const homonymous = structuredClone(hyperattributes);
homonymous.hypergraph.class.find(node => node.id === 'hc_tracked').attributes[0].name = 'epoch';
let homonymResult = semantics.validateSemanticModel(homonymous);
assert.equal(homonymResult.valid, false);
assert.ok(homonymResult.errors.some(error => error.includes('incompatible inherited attribute types for "epoch"')));
assert.equal(semantics.getEffectiveClassAttributes(homonymous, 'satellite').filter(attribute => attribute.name === 'epoch').length, 2,
  'even incompatible homonyms must retain their distinct definition IDs');
homonymous.hypergraph.class.find(node => node.id === 'hc_tracked').attributes[0].type = 'integer';
homonymResult = semantics.validateSemanticModel(homonymous);
assert.equal(homonymResult.valid, true, 'integer and number declarations overlap');
assert.ok(homonymResult.warnings.some(warning => warning.includes('distinct inherited attributes named "epoch"')));
homonymous.hypergraph.class.find(node => node.id === 'hc_tracked').attributes[0].type = 'string | null';
assert.equal(semantics.validateSemanticModel(homonymous).valid, false);
homonymous.hypergraph.class.find(node => node.id === 'hc_tracked').attributes[0].type = 'string | number';
assert.equal(semantics.validateSemanticModel(homonymous).valid, true, 'union types are compared by overlap');
homonymous.hypergraph.class.find(node => node.id === 'hc_tracked').attributes[0].type = 'custom-domain';
homonymResult = semantics.validateSemanticModel(homonymous);
assert.equal(homonymResult.valid, true, 'custom descriptive types remain uninterpreted');
assert.ok(homonymResult.warnings.length > 0);

console.log('HBDS semantics tests passed.');
