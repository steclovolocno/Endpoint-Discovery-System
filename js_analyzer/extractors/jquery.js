'use strict';

const {
  evalStringValues,
  evalString,
  getLine,
  objectKeys,
  findObjectProperty,
} = require('../ast_utils');

const JQ_HOSTS = new Set(['$', 'jQuery']);
const JQ_METHODS = { ajax: null, get: 'GET', post: 'POST', getJSON: 'GET', put: 'PUT', delete: 'DELETE', patch: 'PATCH' };
const NG_METHODS = ['get', 'post', 'put', 'patch', 'delete', 'head'];


function tryExtractJQuery(node, ctx) {
  if (node.type !== 'CallExpression') return [];
  const c = node.callee;
  if (!c || c.type !== 'MemberExpression') return [];
  if (!c.object || c.object.type !== 'Identifier') return [];
  if (!c.property || c.property.type !== 'Identifier') return [];

  if (JQ_HOSTS.has(c.object.name) && Object.prototype.hasOwnProperty.call(JQ_METHODS, c.property.name)) {
    return parseJq(node, ctx, c.property.name);
  }
  if (c.object.name === '$http' && NG_METHODS.indexOf(c.property.name) >= 0) {
    return parseAngular(node, ctx, c.property.name.toUpperCase());
  }
  return [];
}

function parseJq(node, ctx, fnName) {
  const scope = ctx.scope;
  const args = node.arguments || [];
  const presetMethod = JQ_METHODS[fnName];
  let urlEval = { values: [], unresolved: [] };
  let method = presetMethod || 'GET';
  let headers = [];
  let body_params = [];
  let query_params = [];

  if (fnName === 'ajax') {
    const obj = args[0];
    if (obj && obj.type === 'ObjectExpression') {
      const u = findObjectProperty(obj, 'url');
      if (u) urlEval = evalStringValues(u, { scope });
      const t = findObjectProperty(obj, 'type') || findObjectProperty(obj, 'method');
      if (t) {
        const ev = evalString(t, { scope });
        if (ev.value) method = ev.value.toUpperCase();
      }
      const headersNode = findObjectProperty(obj, 'headers');
      if (headersNode && headersNode.type === 'ObjectExpression') headers = objectKeys(headersNode);
      const data = findObjectProperty(obj, 'data');
      if (data && data.type === 'ObjectExpression') {
        if (method === 'GET') query_params = objectKeys(data);
        else body_params = objectKeys(data);
      }
    }
  } else {
    if (args[0]) urlEval = evalStringValues(args[0], { scope });
    if (args[1] && args[1].type === 'ObjectExpression') {
      const keys = objectKeys(args[1]);
      if (method === 'GET') query_params = keys;
      else body_params = keys;
    }
  }

  return materialize(urlEval, {
    kind: 'jquery',
    method,
    headers,
    body_params,
    query_params,
    rawTag: '$.' + fnName,
    line: getLine(node),
  });
}

function parseAngular(node, ctx, method) {
  const scope = ctx.scope;
  const args = node.arguments || [];
  let urlEval = { values: [], unresolved: [] };
  let headers = [];
  let body_params = [];

  if (args[0]) urlEval = evalStringValues(args[0], { scope });

  let configIdx = (method === 'POST' || method === 'PUT' || method === 'PATCH') ? 2 : 1;
  if (configIdx === 2 && args[1] && args[1].type === 'ObjectExpression') {
    body_params = objectKeys(args[1]);
  }
  const cfg = args[configIdx];
  if (cfg && cfg.type === 'ObjectExpression') {
    const headersNode = findObjectProperty(cfg, 'headers');
    if (headersNode && headersNode.type === 'ObjectExpression') headers = objectKeys(headersNode);
  }

  return materialize(urlEval, {
    kind: 'angular',
    method,
    headers,
    body_params,
    rawTag: '$http.' + method.toLowerCase(),
    line: getLine(node),
  });
}

function materialize(urlEval, base) {
  const items = [];
  const values = urlEval.values && urlEval.values.length
    ? urlEval.values
    : [{ value: '', confidence: 'low' }];
  for (const v of values) {
    items.push({
      kind: base.kind,
      url: v.value,
      method: base.method,
      headers: base.headers,
      body_params: base.body_params,
      query_params: base.query_params || [],
      raw: base.rawTag + '(' + (v.value || '?') + ')',
      confidence: v.value ? v.confidence : 'low',
      line: base.line,
      unresolved_parts: urlEval.unresolved || [],
    });
  }
  return items;
}

module.exports = { tryExtractJQuery };
