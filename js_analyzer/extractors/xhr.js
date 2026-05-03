'use strict';

const { evalString, evalStringValues, getLine, memberToString } = require('../ast_utils');

/**
 * Распознавание XMLHttpRequest:
 *   var x = new XMLHttpRequest();
 *   x.open('GET', '/api/foo');
 *   x.setRequestHeader('Content-Type', 'application/json');
 *   x.send(...);
 */
function detectXhrInstances(ast) {
  const xhrVars = new Set();
  if (!ast) return xhrVars;
  walk(ast, (node) => {
    if (node.type === 'VariableDeclaration') {
      for (const decl of node.declarations) {
        if (
          decl && decl.init && decl.init.type === 'NewExpression' &&
          decl.init.callee && decl.init.callee.type === 'Identifier' &&
          decl.init.callee.name === 'XMLHttpRequest' &&
          decl.id && decl.id.type === 'Identifier'
        ) {
          xhrVars.add(decl.id.name);
        }
      }
    }
    if (
      node.type === 'AssignmentExpression' &&
      node.left && node.left.type === 'Identifier' &&
      node.right && node.right.type === 'NewExpression' &&
      node.right.callee && node.right.callee.name === 'XMLHttpRequest'
    ) {
      xhrVars.add(node.left.name);
    }
  });
  return xhrVars;
}

function tryExtractXhrOpen(node, ctx, xhrVars) {
  if (node.type !== 'CallExpression') return [];
  const callee = node.callee;
  if (!callee || callee.type !== 'MemberExpression') return [];
  if (!callee.property || callee.property.name !== 'open') return [];
  if (!callee.object || callee.object.type !== 'Identifier') return [];
  if (!xhrVars.has(callee.object.name)) return [];

  const args = node.arguments || [];
  const methodEval = args[0] ? evalString(args[0], ctx) : { value: 'GET', confidence: 'low', unresolved: [] };
  const urlEval = args[1] ? evalStringValues(args[1], ctx) : { values: [], unresolved: [] };

  const items = [];
  const values = urlEval.values.length ? urlEval.values : [{ value: '', confidence: 'low' }];
  for (const v of values) {
    items.push({
      kind: 'xhr',
      url: v.value,
      method: (methodEval.value || 'GET').toUpperCase(),
      headers: [],
      body_params: [],
      raw: memberToString(callee) + '(...)',
      confidence: v.value ? v.confidence : 'low',
      line: getLine(node),
      unresolved_parts: (methodEval.unresolved || []).concat(urlEval.unresolved || []),
    });
  }
  return items;
}

function walk(node, cb) {
  if (!node || typeof node !== 'object') return;
  if (node.type) cb(node);
  for (const key of Object.keys(node)) {
    if (key === 'loc' || key === 'range' || key === 'parent') continue;
    const v = node[key];
    if (Array.isArray(v)) {
      for (const item of v) walk(item, cb);
    } else if (v && typeof v === 'object' && typeof v.type === 'string') {
      walk(v, cb);
    }
  }
}

module.exports = { detectXhrInstances, tryExtractXhrOpen };
