'use strict';

const {
  evalStringValues,
  evalString,
  getLine,
  objectKeys,
  findObjectProperty,
} = require('../ast_utils');

const AXIOS_METHODS = ['get', 'post', 'put', 'patch', 'delete', 'head', 'options', 'request'];

function tryExtractAxios(node, ctx) {
  if (node.type !== 'CallExpression') return [];
  const c = node.callee;
  if (!c) return [];

  if (c.type === 'Identifier' && c.name === 'axios') {
    return parseAxiosLike(node, ctx, 'GET', null, 'axios');
  }
  if (
    c.type === 'MemberExpression' &&
    c.object && c.object.type === 'Identifier' && c.object.name === 'axios' &&
    c.property && c.property.type === 'Identifier' &&
    AXIOS_METHODS.indexOf(c.property.name) >= 0
  ) {
    const method = c.property.name === 'request' ? 'GET' : c.property.name.toUpperCase();
    return parseAxiosLike(node, ctx, method, null, 'axios');
  }
  return [];
}

/**
 * Универсальный разбор axios-like вызова.
 *
 * @param {Object} node CallExpression
 * @param {Object} ctx  { scope }
 * @param {string} presetMethod метод по умолчанию (для axios.get → GET)
 * @param {Object|null} client http_client-entry для инстанс-вызовов
 * @param {string} kind          'axios' | 'axios_instance'
 */
function parseAxiosLike(node, ctx, presetMethod, client, kind) {
  const scope = ctx.scope;
  const args = node.arguments || [];
  let urlEval = { values: [], unresolved: [] };
  let method = presetMethod || 'GET';
  let headers = client ? (client.defaultHeaders || []).slice() : [];
  let body_params = [];
  let query_params = [];
  let content_type = null;

  const isObjectFirstArg = args.length === 1 && args[0] && args[0].type === 'ObjectExpression';

  if (isObjectFirstArg) {
    const obj = args[0];
    const u = findObjectProperty(obj, 'url');
    if (u) urlEval = evalStringValues(u, { scope });
    const m = findObjectProperty(obj, 'method');
    if (m) {
      const ev = evalString(m, { scope });
      if (ev.value) method = ev.value.toUpperCase();
    }
    const headersNode = findObjectProperty(obj, 'headers');
    if (headersNode && headersNode.type === 'ObjectExpression') {
      headers = mergeKeys(headers, objectKeys(headersNode));
      const ct = findObjectProperty(headersNode, 'Content-Type') || findObjectProperty(headersNode, 'content-type');
      if (ct) {
        const ev = evalString(ct, { scope });
        if (ev.value) content_type = ev.value;
      }
    }
    const params = findObjectProperty(obj, 'params');
    if (params && params.type === 'ObjectExpression') query_params = objectKeys(params);
    const data = findObjectProperty(obj, 'data');
    if (data && data.type === 'ObjectExpression') body_params = objectKeys(data);
  } else {
    if (args[0]) urlEval = evalStringValues(args[0], { scope });
    if (['POST', 'PUT', 'PATCH'].indexOf(method) >= 0) {
      if (args[1] && args[1].type === 'ObjectExpression') body_params = objectKeys(args[1]);
      const opts = args[2];
      if (opts && opts.type === 'ObjectExpression') {
        const headersNode = findObjectProperty(opts, 'headers');
        if (headersNode && headersNode.type === 'ObjectExpression') {
          headers = mergeKeys(headers, objectKeys(headersNode));
        }
        const params = findObjectProperty(opts, 'params');
        if (params && params.type === 'ObjectExpression') query_params = objectKeys(params);
      }
    } else {
      const opts = args[1];
      if (opts && opts.type === 'ObjectExpression') {
        const headersNode = findObjectProperty(opts, 'headers');
        if (headersNode && headersNode.type === 'ObjectExpression') {
          headers = mergeKeys(headers, objectKeys(headersNode));
        }
        const params = findObjectProperty(opts, 'params');
        if (params && params.type === 'ObjectExpression') query_params = objectKeys(params);
      }
    }
  }

  const baseURL = client ? client.baseURL || '' : '';
  const finalValues = applyBaseUrl(urlEval.values, baseURL, client && client.baseURLConfidence);

  const items = [];
  const values = finalValues.length ? finalValues : [{ value: '', confidence: 'low' }];
  const reportKind = client ? (kind || 'axios_instance') : 'axios';
  const tag = client ? `${reportKind}.${method.toLowerCase()}` : 'axios.' + method.toLowerCase();
  for (const v of values) {
    items.push({
      kind: reportKind,
      url: v.value,
      method,
      headers,
      body_params,
      query_params,
      content_type,
      raw: tag + '(' + (v.value || '?') + ')',
      confidence: v.value ? v.confidence : 'low',
      line: getLine(node),
      unresolved_parts: urlEval.unresolved || [],
    });
  }
  return items;
}

function applyBaseUrl(values, baseURL, baseConfidence) {
  if (!baseURL) return values;
  if (!values.length) return [{ value: baseURL, confidence: baseConfidence || 'medium' }];
  const out = [];
  for (const v of values) {
    if (!v.value) {
      out.push({ value: baseURL, confidence: baseConfidence || 'medium' });
      continue;
    }
    if (/^https?:\/\//i.test(v.value)) {
      out.push(v);
      continue;
    }
    const combined = joinPath(baseURL, v.value);
    const conf = v.confidence === 'high' && baseConfidence === 'high' ? 'high' :
      (v.confidence === 'low' || baseConfidence === 'low' ? 'low' : 'medium');
    out.push({ value: combined, confidence: conf });
  }
  return out;
}

function joinPath(base, rel) {
  if (!base) return rel;
  if (!rel) return base;
  if (base.endsWith('/') && rel.startsWith('/')) return base + rel.slice(1);
  if (!base.endsWith('/') && !rel.startsWith('/')) return base + '/' + rel;
  return base + rel;
}

function mergeKeys(a, b) {
  const seen = new Set(a);
  const out = a.slice();
  for (const k of b) {
    if (!seen.has(k)) {
      seen.add(k);
      out.push(k);
    }
  }
  return out;
}

module.exports = { tryExtractAxios, parseAxiosLike, applyBaseUrl, joinPath };
