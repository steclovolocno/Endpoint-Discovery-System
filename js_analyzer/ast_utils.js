'use strict';

/**
 * Утилиты разбора AST.
 *
 * Реализует:
 *   - scope-цепочки (program + функции) с подъёмом по родителям;
 *   - анализ инициализаторов VariableDeclaration / AssignmentExpression
 *     для констант, объектов-таблиц, axios/ky/got-инстансов, new URL и т.п.;
 *   - вычисление множества возможных строковых значений (evalStringValues),
 *     поддерживающее:
 *         * ConditionalExpression и LogicalExpression (||, ??, &&) — оба варианта;
 *         * BinaryExpression '+' и TemplateLiteral — декартово произведение;
 *         * Identifier и MemberExpression — резолвятся через scope-цепочку;
 *         * Member-access по объектам (`ROUTES.user`, `ROUTES['user']`),
 *           включая computed unknown-ключ — возвращает все строковые значения объекта;
 *         * Object.freeze({...}) — раскрытие;
 *         * new URL(path, base) и new Request(url) — конкатенация;
 *         * String#replace(literal, literal) — эмуляция;
 *         * [a,b].join(sep) с inline-массивом.
 */

const MAX_VALUES = 8;

function getLine(node) {
  if (!node || !node.loc || !node.loc.start) return null;
  return node.loc.start.line;
}

function memberToString(node) {
  try {
    if (!node) return null;
    if (node.type === 'Identifier') return node.name;
    if (node.type === 'ThisExpression') return 'this';
    if (node.type === 'Literal') return String(node.value);
    if (node.type === 'MemberExpression') {
      const obj = memberToString(node.object) || '?';
      if (node.computed) {
        const prop = node.property && node.property.type === 'Literal'
          ? String(node.property.value)
          : '?';
        return obj + '[' + prop + ']';
      }
      const prop = node.property && node.property.name ? node.property.name : '?';
      return obj + '.' + prop;
    }
    return null;
  } catch (_e) {
    return null;
  }
}

function objectKeys(node) {
  if (!node || node.type !== 'ObjectExpression') return [];
  const keys = [];
  for (const prop of node.properties) {
    if (prop.type !== 'Property') continue;
    if (prop.key.type === 'Identifier') keys.push(prop.key.name);
    else if (prop.key.type === 'Literal') keys.push(String(prop.key.value));
  }
  return keys;
}

function findObjectProperty(node, name) {
  if (!node || node.type !== 'ObjectExpression') return null;
  for (const prop of node.properties) {
    if (prop.type !== 'Property') continue;
    let key = null;
    if (prop.key.type === 'Identifier') key = prop.key.name;
    else if (prop.key.type === 'Literal') key = String(prop.key.value);
    if (key === name) return prop.value;
  }
  return null;
}

function unwrapFreeze(node) {
  if (!node) return node;
  if (
    node.type === 'CallExpression' &&
    node.callee && node.callee.type === 'MemberExpression' &&
    node.callee.object && node.callee.object.type === 'Identifier' &&
    node.callee.object.name === 'Object' &&
    node.callee.property && node.callee.property.type === 'Identifier' &&
    (node.callee.property.name === 'freeze' || node.callee.property.name === 'assign') &&
    node.arguments && node.arguments.length >= 1
  ) {
    return unwrapFreeze(node.arguments[0]);
  }
  return node;
}

function createScope(parent, kind) {
  return { parent, vars: new Map(), kind: kind || 'program' };
}

function lookupScope(scope, name) {
  let s = scope;
  while (s) {
    if (s.vars.has(name)) return s.vars.get(name);
    s = s.parent;
  }
  return null;
}

function nearestFunctionScope(scope) {
  let s = scope;
  while (s && s.kind === 'block') s = s.parent;
  return s || scope;
}

function findScopeForAncestors(ancestors, scopeMap, rootScope) {
  for (let i = ancestors.length - 1; i >= 0; i--) {
    const sc = scopeMap.get(ancestors[i]);
    if (sc) return sc;
  }
  return rootScope;
}

function buildScopes(ast) {
  const scopeMap = new Map();
  const programScope = createScope(null, 'program');
  scopeMap.set(ast, programScope);

  function visit(node, currentScope, parentNode) {
    if (!node || typeof node !== 'object' || typeof node.type !== 'string') return;

    let nodeScope = currentScope;

    if (
      node.type === 'FunctionDeclaration' ||
      node.type === 'FunctionExpression' ||
      node.type === 'ArrowFunctionExpression'
    ) {
      nodeScope = createScope(currentScope, 'function');
      scopeMap.set(node, nodeScope);
      for (const p of node.params || []) {
        if (p && p.type === 'Identifier') {
          nodeScope.vars.set(p.name, { kind: 'unknown' });
        }
      }
    } else if (
      node.type === 'BlockStatement' &&
      parentNode &&
      parentNode.type !== 'FunctionDeclaration' &&
      parentNode.type !== 'FunctionExpression' &&
      parentNode.type !== 'ArrowFunctionExpression'
    ) {
      nodeScope = createScope(currentScope, 'block');
      scopeMap.set(node, nodeScope);
    } else if (node.type === 'CatchClause' && node.param && node.param.type === 'Identifier') {
      nodeScope = createScope(currentScope, 'block');
      nodeScope.vars.set(node.param.name, { kind: 'unknown' });
      scopeMap.set(node, nodeScope);
    } else if (
      (node.type === 'ForStatement' || node.type === 'ForOfStatement' || node.type === 'ForInStatement')
    ) {
      nodeScope = createScope(currentScope, 'block');
      scopeMap.set(node, nodeScope);
    }

    if (node.type === 'VariableDeclaration') {
      const target = node.kind === 'var' ? nearestFunctionScope(currentScope) : currentScope;
      for (const decl of node.declarations) {
        if (
          decl &&
          decl.id && decl.id.type === 'Identifier' &&
          decl.init
        ) {
          const entry = analyzeInitExpression(decl.init, currentScope);
          if (entry) target.vars.set(decl.id.name, entry);
        }
      }
    }

    if (
      node.type === 'AssignmentExpression' &&
      node.operator === '=' &&
      node.left && node.left.type === 'Identifier' &&
      node.right
    ) {
      const existing = lookupScope(currentScope, node.left.name);
      if (!existing) {
        const entry = analyzeInitExpression(node.right, currentScope);
        if (entry) nearestFunctionScope(currentScope).vars.set(node.left.name, entry);
      }
    }

    for (const key of Object.keys(node)) {
      if (key === 'loc' || key === 'range' || key === 'parent') continue;
      const v = node[key];
      if (Array.isArray(v)) {
        for (const item of v) visit(item, nodeScope, node);
      } else if (v && typeof v === 'object' && typeof v.type === 'string') {
        visit(v, nodeScope, node);
      }
    }
  }

  visit(ast, programScope, null);
  return { rootScope: programScope, scopeMap };
}

function analyzeInitExpression(rawNode, scope) {
  if (!rawNode) return null;
  const node = unwrapFreeze(rawNode);

  if (node.type === 'ObjectExpression') {
    const entry = { kind: 'object', properties: new Map() };
    for (const prop of node.properties) {
      if (prop.type !== 'Property') continue;
      let key = null;
      if (prop.key.type === 'Identifier') key = prop.key.name;
      else if (prop.key.type === 'Literal') key = String(prop.key.value);
      if (key === null) continue;
      const child = analyzeInitExpression(prop.value, scope);
      if (child) entry.properties.set(key, child);
    }
    return entry;
  }

  if (node.type === 'ArrayExpression') {
    const items = [];
    for (const el of node.elements) {
      const child = analyzeInitExpression(el, scope);
      if (child) items.push(child);
    }
    return { kind: 'array', items };
  }

  if (node.type === 'CallExpression') {
    const c = node.callee;
    if (
      c && c.type === 'MemberExpression' &&
      c.object && c.object.type === 'Identifier' &&
      c.property && c.property.type === 'Identifier' &&
      (c.property.name === 'create' || c.property.name === 'extend')
    ) {
      const lib = c.object.name;
      if (lib === 'axios' || lib === 'ky' || lib === 'got') {
        const cfg = node.arguments && node.arguments[0];
        const entry = {
          kind: 'http_client',
          library: lib,
          baseURL: '',
          baseURLConfidence: 'low',
          defaultHeaders: [],
        };
        if (cfg && cfg.type === 'ObjectExpression') {
          const baseProp =
            findObjectProperty(cfg, 'baseURL') ||
            findObjectProperty(cfg, 'baseUrl') ||
            findObjectProperty(cfg, 'prefixUrl');
          if (baseProp) {
            const ev = evalStringValues(baseProp, { scope });
            if (ev.values.length) {
              entry.baseURL = ev.values[0].value;
              entry.baseURLConfidence = ev.values[0].confidence;
            }
          }
          const headers = findObjectProperty(cfg, 'headers');
          if (headers && headers.type === 'ObjectExpression') {
            entry.defaultHeaders = objectKeys(headers);
          }
        }
        return entry;
      }
    }

    const ev = evalStringValues(node, { scope });
    if (ev.values.length) {
      return { kind: 'string', value: ev.values[0].value, confidence: ev.values[0].confidence };
    }
    return null;
  }

  if (node.type === 'NewExpression') {
    if (node.callee && node.callee.type === 'Identifier' && node.callee.name === 'URL') {
      const out = tryEvalNewUrl(node, scope);
      if (out && out.length) {
        return { kind: 'string', value: out[0].value, confidence: out[0].confidence };
      }
    }
    if (node.callee && node.callee.type === 'Identifier' && node.callee.name === 'URLSearchParams') {
      const arg = node.arguments && node.arguments[0];
      if (arg && arg.type === 'ObjectExpression') {
        const pairs = [];
        const keys = [];
        for (const prop of arg.properties) {
          if (prop.type !== 'Property') continue;
          let key = null;
          if (prop.key.type === 'Identifier') key = prop.key.name;
          else if (prop.key.type === 'Literal') key = String(prop.key.value);
          if (key === null) continue;
          keys.push(key);
          const ev = evalStringValues(prop.value, { scope });
          const value = ev.values.length ? ev.values[0].value : null;
          pairs.push({ key, value });
        }
        return { kind: 'urlsearchparams', keys, pairs };
      }
      if (arg && arg.type === 'ArrayExpression') {
        const pairs = [];
        const keys = [];
        for (const el of arg.elements) {
          if (el && el.type === 'ArrayExpression' && el.elements[0]) {
            const evK = evalStringValues(el.elements[0], { scope });
            const key = evK.values.length ? evK.values[0].value : null;
            if (!key) continue;
            keys.push(key);
            let value = null;
            if (el.elements[1]) {
              const evV = evalStringValues(el.elements[1], { scope });
              if (evV.values.length) value = evV.values[0].value;
            }
            pairs.push({ key, value });
          }
        }
        return { kind: 'urlsearchparams', keys, pairs };
      }
    }
    return null;
  }

  if (
    node.type === 'Literal' ||
    node.type === 'TemplateLiteral' ||
    node.type === 'BinaryExpression' ||
    node.type === 'Identifier' ||
    node.type === 'ConditionalExpression' ||
    node.type === 'LogicalExpression' ||
    node.type === 'MemberExpression'
  ) {
    const ev = evalStringValues(node, { scope });
    if (ev.values.length === 1) {
      return { kind: 'string', value: ev.values[0].value, confidence: ev.values[0].confidence };
    }
    if (ev.values.length > 1) {
      return { kind: 'string_set', values: ev.values.slice() };
    }
  }

  return null;
}

function minConf(a, b) {
  const order = { high: 2, medium: 1, low: 0 };
  return order[a] < order[b] ? a : b;
}

function dedupValues(values) {
  const seen = new Map();
  for (const v of values) {
    if (v.value === null || v.value === undefined) continue;
    const prev = seen.get(v.value);
    if (!prev || (v.confidence === 'high' && prev.confidence !== 'high')) {
      seen.set(v.value, v);
    }
  }
  return Array.from(seen.values()).slice(0, MAX_VALUES);
}

function product(arrays) {
  let res = [{ value: '', confidence: 'high' }];
  for (const arr of arrays) {
    if (!arr || !arr.length) return [];
    const next = [];
    outer: for (const a of res) {
      for (const b of arr) {
        next.push({ value: (a.value || '') + (b.value || ''), confidence: minConf(a.confidence, b.confidence) });
        if (next.length >= MAX_VALUES * 2) break outer;
      }
    }
    res = dedupValues(next);
    if (!res.length) return [];
  }
  return res;
}

function interpose(parts, sepValues) {
  const out = [];
  const safeSep = (sepValues && sepValues.length) ? sepValues : [{ value: '', confidence: 'high' }];
  for (let i = 0; i < parts.length; i++) {
    out.push(parts[i].length ? parts[i] : [{ value: '?', confidence: 'low' }]);
    if (i < parts.length - 1) out.push(safeSep);
  }
  return out;
}

function flattenObjectStrings(entry) {
  const out = [];
  function walk(e) {
    if (!e) return;
    if (e.kind === 'string') out.push(e.value);
    else if (e.kind === 'object') {
      for (const v of e.properties.values()) walk(v);
    } else if (e.kind === 'array') {
      for (const v of e.items) walk(v);
    }
  }
  walk(entry);
  return out;
}

function resolveMember(node, scope) {
  if (!node || node.type !== 'MemberExpression') return null;
  let obj = null;
  if (node.object.type === 'Identifier') {
    obj = lookupScope(scope, node.object.name);
  } else if (node.object.type === 'MemberExpression') {
    obj = resolveMember(node.object, scope);
  }
  if (!obj) return null;
  if (obj.kind !== 'object' && obj.kind !== 'array') return obj;

  let key = null;
  if (!node.computed && node.property.type === 'Identifier') key = node.property.name;
  else if (node.property.type === 'Literal') key = String(node.property.value);
  if (key === null) {
    return obj;
  }
  if (obj.kind === 'object') return obj.properties.get(key) || null;
  if (obj.kind === 'array') {
    const idx = parseInt(key, 10);
    if (Number.isInteger(idx) && idx >= 0 && idx < obj.items.length) return obj.items[idx];
  }
  return null;
}

function tryEvalNewUrl(node, scope) {
  if (!node || node.type !== 'NewExpression') return [];
  if (!node.callee || node.callee.type !== 'Identifier' || node.callee.name !== 'URL') return [];
  const args = node.arguments || [];
  if (!args[0]) return [];
  const pathVals = evalStringValues(args[0], { scope });
  const baseVals = args[1]
    ? evalStringValues(args[1], { scope })
    : { values: [{ value: '', confidence: 'high' }], unresolved: [] };
  if (!pathVals.values.length) return [];
  if (!baseVals.values.length) baseVals.values = [{ value: '', confidence: 'low' }];

  const out = [];
  for (const p of pathVals.values) {
    for (const b of baseVals.values) {
      let combined;
      try {
        if (b.value && /^https?:\/\//i.test(b.value)) {
          combined = new URL(p.value, b.value).toString();
        } else {
          combined = (b.value || '') + (p.value || '');
        }
      } catch (_e) {
        combined = (b.value || '') + (p.value || '');
      }
      out.push({ value: combined, confidence: minConf(p.confidence, b.confidence) });
    }
  }
  return dedupValues(out);
}

function evalStringValues(node, ctx) {
  if (!node) return { values: [], unresolved: [] };
  ctx = ctx || {};
  let scope = ctx.scope;
  if (!scope && ctx.constants) {
    scope = createScope(null);
    for (const [name, value] of ctx.constants.entries()) {
      scope.vars.set(name, { kind: 'string', value, confidence: 'medium' });
    }
  }

  switch (node.type) {
    case 'Literal': {
      if (typeof node.value === 'string') {
        return { values: [{ value: node.value, confidence: 'high' }], unresolved: [] };
      }
      if (typeof node.value === 'number' || typeof node.value === 'boolean') {
        return { values: [{ value: String(node.value), confidence: 'high' }], unresolved: [] };
      }
      if (node.value === null) {
        return { values: [{ value: 'null', confidence: 'high' }], unresolved: [] };
      }
      return { values: [], unresolved: [] };
    }

    case 'TemplateLiteral': {
      const arrs = [];
      const unresolved = [];
      for (let i = 0; i < node.quasis.length; i++) {
        arrs.push([{ value: node.quasis[i].value.cooked || '', confidence: 'high' }]);
        if (i < node.expressions.length) {
          const sub = evalStringValues(node.expressions[i], { scope });
          if (sub.values.length) {
            arrs.push(sub.values);
          } else {
            arrs.push([{ value: '${' + (sub.unresolved.length ? sub.unresolved.join(',') : '?') + '}', confidence: 'low' }]);
            for (const u of (sub.unresolved.length ? sub.unresolved : ['template_expr'])) unresolved.push(u);
          }
        }
      }
      return { values: product(arrs), unresolved };
    }

    case 'BinaryExpression': {
      if (node.operator !== '+') return { values: [], unresolved: [] };
      const left = evalStringValues(node.left, { scope });
      const right = evalStringValues(node.right, { scope });
      const safeLeft = left.values.length ? left.values : [{ value: '${?}', confidence: 'low' }];
      const safeRight = right.values.length ? right.values : [{ value: '${?}', confidence: 'low' }];
      return {
        values: product([safeLeft, safeRight]),
        unresolved: (left.unresolved || []).concat(right.unresolved || []),
      };
    }

    case 'ConditionalExpression': {
      const c = evalStringValues(node.consequent, { scope });
      const a = evalStringValues(node.alternate, { scope });
      return {
        values: dedupValues((c.values || []).concat(a.values || [])),
        unresolved: (c.unresolved || []).concat(a.unresolved || []),
      };
    }

    case 'LogicalExpression': {
      const l = evalStringValues(node.left, { scope });
      const r = evalStringValues(node.right, { scope });
      return {
        values: dedupValues((l.values || []).concat(r.values || [])),
        unresolved: (l.unresolved || []).concat(r.unresolved || []),
      };
    }

    case 'Identifier': {
      const entry = lookupScope(scope, node.name);
      if (entry && entry.kind === 'string') {
        return { values: [{ value: entry.value, confidence: entry.confidence || 'medium' }], unresolved: [] };
      }
      if (entry && entry.kind === 'string_set') {
        return { values: entry.values.slice(), unresolved: [] };
      }
      if (entry && (entry.kind === 'object' || entry.kind === 'array')) {
        const flat = flattenObjectStrings(entry).map((v) => ({ value: v, confidence: 'low' }));
        return { values: dedupValues(flat), unresolved: ['member_unresolved'] };
      }
      return { values: [], unresolved: [node.name] };
    }

    case 'MemberExpression': {
      const resolved = resolveMember(node, scope);
      if (resolved && resolved.kind === 'string') {
        return { values: [{ value: resolved.value, confidence: resolved.confidence || 'medium' }], unresolved: [] };
      }
      if (resolved && resolved.kind === 'string_set') {
        return { values: resolved.values.slice(), unresolved: [] };
      }
      if (resolved && (resolved.kind === 'object' || resolved.kind === 'array')) {
        const flat = flattenObjectStrings(resolved).map((v) => ({ value: v, confidence: 'low' }));
        return { values: dedupValues(flat), unresolved: ['member_unresolved'] };
      }
      return { values: [], unresolved: [memberToString(node) || 'member'] };
    }

    case 'CallExpression': {
      if (
        node.callee && node.callee.type === 'Identifier' &&
        (node.callee.name === 'String' || node.callee.name === 'Number') &&
        node.arguments && node.arguments[0]
      ) {
        return evalStringValues(node.arguments[0], { scope });
      }

      if (
        node.callee && node.callee.type === 'MemberExpression' &&
        node.callee.property && node.callee.property.type === 'Identifier' &&
        node.callee.property.name === 'toString' &&
        node.callee.object && node.callee.object.type === 'Identifier'
      ) {
        const entry = lookupScope(scope, node.callee.object.name);
        if (entry && entry.kind === 'urlsearchparams') {
          const pairs = entry.pairs || (entry.keys || []).map((k) => ({ key: k, value: null }));
          if (pairs.length) {
            const qs = pairs
              .map(({ key, value }) => `${key}=${value !== null && value !== undefined ? value : ''}`)
              .join('&');
            const allKnown = pairs.every((p) => p.value !== null && p.value !== undefined);
            return {
              values: [{ value: qs, confidence: allKnown ? 'high' : 'medium' }],
              unresolved: [],
            };
          }
        }
      }

      if (
        node.callee && node.callee.type === 'MemberExpression' &&
        node.callee.property && node.callee.property.type === 'Identifier' &&
        node.callee.property.name === 'join' &&
        node.callee.object && node.callee.object.type === 'ArrayExpression'
      ) {
        const sepEval = node.arguments[0]
          ? evalStringValues(node.arguments[0], { scope })
          : { values: [{ value: '', confidence: 'high' }], unresolved: [] };
        const parts = node.callee.object.elements.map((el) => evalStringValues(el, { scope }).values);
        return { values: product(interpose(parts, sepEval.values)), unresolved: [] };
      }

      if (
        node.callee && node.callee.type === 'MemberExpression' &&
        node.callee.property && node.callee.property.type === 'Identifier' &&
        node.callee.property.name === 'replace' &&
        node.arguments && node.arguments.length >= 2
      ) {
        const objR = evalStringValues(node.callee.object, { scope });
        const fromR = evalStringValues(node.arguments[0], { scope });
        const toR = evalStringValues(node.arguments[1], { scope });
        if (objR.values.length && fromR.values.length && toR.values.length) {
          const out = [];
          for (const o of objR.values) {
            for (const f of fromR.values) {
              for (const t of toR.values) {
                try {
                  const replaced = String(o.value).split(f.value).join(t.value);
                  out.push({ value: replaced, confidence: 'medium' });
                } catch (_e) {}
              }
            }
          }
          return { values: dedupValues(out), unresolved: [] };
        }
      }

      const inner = unwrapFreeze(node);
      if (inner !== node) return evalStringValues(inner, { scope });
      return { values: [], unresolved: [] };
    }

    case 'NewExpression': {
      if (node.callee && node.callee.type === 'Identifier') {
        if (node.callee.name === 'URL') {
          return { values: tryEvalNewUrl(node, scope), unresolved: [] };
        }
        if (node.callee.name === 'Request' && node.arguments && node.arguments[0]) {
          return evalStringValues(node.arguments[0], { scope });
        }
      }
      return { values: [], unresolved: [] };
    }

    case 'ArrayExpression': {
      const parts = node.elements.map((el) => evalStringValues(el, { scope }).values);
      return { values: product(interpose(parts, [{ value: ',', confidence: 'high' }])), unresolved: [] };
    }

    default:
      return { values: [], unresolved: ['unsupported:' + node.type] };
  }
}

function evalString(node, ctx) {
  const r = evalStringValues(node, ctx || {});
  if (!r.values.length) {
    return { value: null, confidence: 'low', unresolved: r.unresolved || [] };
  }
  const v = r.values[0];
  return { value: v.value, confidence: v.confidence, unresolved: r.unresolved || [] };
}

module.exports = {
  getLine,
  memberToString,
  objectKeys,
  findObjectProperty,
  unwrapFreeze,
  createScope,
  lookupScope,
  buildScopes,
  findScopeForAncestors,
  analyzeInitExpression,
  evalStringValues,
  evalString,
  resolveMember,
  flattenObjectStrings,
  tryEvalNewUrl,
  minConf,
  dedupValues,
};
