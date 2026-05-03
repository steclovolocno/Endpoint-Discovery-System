'use strict';

const {
  evalStringValues,
  getLine,
  objectKeys,
  findObjectProperty,
  evalString,
} = require('../ast_utils');

/**
 * Распознавание fetch(url, opts), включая ConditionalExpression в URL,
 * fetch(new URL(...)), fetch(new Request(...)) — обработано на уровне evalStringValues.
 */
function tryExtractFetch(node, ctx) {
  if (node.type !== 'CallExpression') return [];
  if (!isFetchCallee(node.callee)) return [];

  const args = node.arguments || [];
  const urlNode = args[0];
  const optsNode = args[1];
  const scope = ctx.scope;

  let urlEval = { values: [], unresolved: [] };
  let requestOpts = null;
  if (urlNode && urlNode.type === 'ObjectExpression') {
    const u = findObjectProperty(urlNode, 'url');
    if (u) urlEval = evalStringValues(u, { scope });
  } else if (
    urlNode && urlNode.type === 'NewExpression' &&
    urlNode.callee && urlNode.callee.type === 'Identifier' &&
    urlNode.callee.name === 'Request' &&
    urlNode.arguments && urlNode.arguments[0]
  ) {
    urlEval = evalStringValues(urlNode.arguments[0], { scope });
    if (urlNode.arguments[1] && urlNode.arguments[1].type === 'ObjectExpression') {
      requestOpts = urlNode.arguments[1];
    }
  } else if (urlNode) {
    urlEval = evalStringValues(urlNode, { scope });
  }

  let method = 'GET';
  let headers = [];
  let body_params = [];
  let content_type = null;

  const optsObject = (optsNode && optsNode.type === 'ObjectExpression')
    ? optsNode
    : (urlNode && urlNode.type === 'ObjectExpression' ? urlNode : requestOpts);

  if (optsObject) {
    const m = findObjectProperty(optsObject, 'method');
    if (m) {
      const ev = evalString(m, { scope });
      if (ev.value) method = ev.value.toUpperCase();
    }
    const h = findObjectProperty(optsObject, 'headers');
    if (h && h.type === 'ObjectExpression') {
      headers = objectKeys(h);
      const ct = findObjectProperty(h, 'Content-Type') || findObjectProperty(h, 'content-type');
      if (ct) {
        const ev = evalString(ct, { scope });
        if (ev.value) content_type = ev.value;
      }
    }
    const body = findObjectProperty(optsObject, 'body');
    if (body && body.type === 'ObjectExpression') {
      body_params = objectKeys(body);
    }
  }

  return materialize(urlEval, {
    kind: 'fetch',
    method,
    headers,
    body_params,
    content_type,
    rawTag: 'fetch',
    line: getLine(node),
  });
}

function isFetchCallee(callee) {
  if (!callee) return false;
  if (callee.type === 'Identifier' && callee.name === 'fetch') return true;
  if (callee.type === 'MemberExpression' && callee.property && callee.property.name === 'fetch') {
    if (callee.object.type === 'Identifier' && ['window', 'self', 'globalThis'].indexOf(callee.object.name) >= 0) {
      return true;
    }
  }
  return false;
}

function materialize(urlEval, base) {
  const items = [];
  const values = urlEval.values && urlEval.values.length
    ? urlEval.values
    : [{ value: '', confidence: 'low' }];
  for (const v of values) {
    items.push(Object.assign({}, base, {
      url: v.value,
      raw: base.rawTag + '(' + (v.value || '?') + ')',
      confidence: v.value ? v.confidence : 'low',
      unresolved_parts: urlEval.unresolved || [],
    }));
  }
  return items;
}

module.exports = { tryExtractFetch };
