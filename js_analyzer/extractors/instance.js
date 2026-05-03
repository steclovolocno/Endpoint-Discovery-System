'use strict';

/**
 * Распознавание вызовов http-инстансов:
 *   const api = axios.create({ baseURL: '/api' });
 *   api.get('/users');                       // → GET /api/users
 *   api({ url: '/x', method: 'POST' });      // → POST /api/x
 *
 *   const httpKy = ky.create({ prefixUrl: 'https://x.test/api' });
 *   httpKy.get('users');                     // → GET https://x.test/api/users
 *
 *   const g = got.extend({ prefixUrl: '/svc' });
 *   g.post('items', { json: { name: 1 } });  // → POST /svc/items
 *
 * Сами axios.create / ky.create / got.extend регистрируются в scope как
 * { kind:'http_client', library, baseURL } через analyzeInitExpression.
 */

const { evalStringValues, evalString, getLine, objectKeys, findObjectProperty, lookupScope } = require('../ast_utils');
const { parseAxiosLike } = require('./axios');

const KY_GOT_METHODS = new Set(['get', 'post', 'put', 'patch', 'delete', 'head']);

function tryExtractInstanceCall(node, ctx) {
  if (node.type !== 'CallExpression') return [];
  const c = node.callee;
  if (!c) return [];

  let instanceName = null;
  let methodName = null;

  if (c.type === 'Identifier') {
    instanceName = c.name;
    methodName = null;
  } else if (
    c.type === 'MemberExpression' &&
    c.object && c.object.type === 'Identifier' &&
    c.property && c.property.type === 'Identifier'
  ) {
    instanceName = c.object.name;
    methodName = c.property.name;
  } else {
    return [];
  }

  const entry = lookupScope(ctx.scope, instanceName);
  if (!entry || entry.kind !== 'http_client') return [];

  const lib = entry.library;
  if (lib === 'axios') {
    if (methodName && !methodMatchesAxios(methodName)) return [];
    const presetMethod = methodName
      ? (methodName === 'request' ? 'GET' : methodName.toUpperCase())
      : 'GET';
    return parseAxiosLike(node, ctx, presetMethod, entry, 'axios_instance');
  }

  if (lib === 'ky' || lib === 'got') {
    if (!methodName || !KY_GOT_METHODS.has(methodName)) return [];
    return parseKyLike(node, ctx, methodName.toUpperCase(), entry, lib);
  }

  return [];
}

function methodMatchesAxios(name) {
  return ['get', 'post', 'put', 'patch', 'delete', 'head', 'options', 'request'].indexOf(name) >= 0;
}

function parseKyLike(node, ctx, method, client, library) {
  const scope = ctx.scope;
  const args = node.arguments || [];
  let urlEval = args[0] ? evalStringValues(args[0], { scope }) : { values: [], unresolved: [] };
  let headers = (client.defaultHeaders || []).slice();
  let body_params = [];
  let query_params = [];

  const opts = args[1];
  if (opts && opts.type === 'ObjectExpression') {
    const headersNode = findObjectProperty(opts, 'headers');
    if (headersNode && headersNode.type === 'ObjectExpression') {
      const more = objectKeys(headersNode);
      for (const k of more) if (headers.indexOf(k) < 0) headers.push(k);
    }
    const searchParams =
      findObjectProperty(opts, 'searchParams') ||
      findObjectProperty(opts, 'searchparams');
    if (searchParams && searchParams.type === 'ObjectExpression') {
      query_params = objectKeys(searchParams);
    }
    const json = findObjectProperty(opts, 'json');
    if (json && json.type === 'ObjectExpression') body_params = objectKeys(json);
    const form = findObjectProperty(opts, 'form');
    if (form && form.type === 'ObjectExpression') body_params = objectKeys(form);
  }

  const baseURL = client.baseURL || '';
  const finalValues = applyPrefix(urlEval.values, baseURL, client.baseURLConfidence);

  const items = [];
  const values = finalValues.length ? finalValues : [{ value: '', confidence: 'low' }];
  for (const v of values) {
    items.push({
      kind: library === 'ky' ? 'ky' : 'got',
      url: v.value,
      method,
      headers,
      body_params,
      query_params,
      raw: library + '.' + method.toLowerCase() + '(' + (v.value || '?') + ')',
      confidence: v.value ? v.confidence : 'low',
      line: getLine(node),
      unresolved_parts: urlEval.unresolved || [],
    });
  }
  return items;
}

function applyPrefix(values, prefix, prefixConfidence) {
  if (!prefix) return values;
  if (!values.length) return [{ value: prefix, confidence: prefixConfidence || 'medium' }];
  const out = [];
  for (const v of values) {
    if (!v.value) {
      out.push({ value: prefix, confidence: prefixConfidence || 'medium' });
      continue;
    }
    if (/^https?:\/\//i.test(v.value)) {
      out.push(v);
      continue;
    }
    let combined;
    try {
      if (/^https?:\/\//i.test(prefix)) {
        const baseUrl = prefix.endsWith('/') ? prefix : prefix + '/';
        const path = v.value.startsWith('/') ? v.value.slice(1) : v.value;
        combined = new URL(path, baseUrl).toString();
      } else {
        combined = joinPath(prefix, v.value);
      }
    } catch (_e) {
      combined = joinPath(prefix, v.value);
    }
    const conf = v.confidence === 'high' && prefixConfidence === 'high'
      ? 'high'
      : (v.confidence === 'low' || prefixConfidence === 'low' ? 'low' : 'medium');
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

module.exports = { tryExtractInstanceCall };
