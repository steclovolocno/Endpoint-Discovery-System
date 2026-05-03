'use strict';

const { evalStringValues, getLine } = require('../ast_utils');

/**
 * Распознавание new WebSocket(url) и new EventSource(url).
 * URL может быть: литерал, переменная (resolved через scope), template literal,
 * conditional expression, new URL(...).
 */
function tryExtractWebSocketLike(node, ctx) {
  if (!node || node.type !== 'NewExpression') return [];
  const c = node.callee;
  if (!c || c.type !== 'Identifier') return [];
  const isWs = c.name === 'WebSocket';
  const isEs = c.name === 'EventSource';
  if (!isWs && !isEs) return [];

  const args = node.arguments || [];
  if (!args[0]) return [];

  const ev = evalStringValues(args[0], { scope: ctx.scope });
  const items = [];
  const values = ev.values && ev.values.length ? ev.values : [{ value: '', confidence: 'low' }];
  for (const v of values) {
    items.push({
      kind: isWs ? 'websocket' : 'eventsource',
      url: v.value,
      method: 'GET',
      headers: [],
      body_params: [],
      query_params: [],
      raw: 'new ' + c.name + '(' + (v.value || '?') + ')',
      confidence: v.value ? v.confidence : 'low',
      line: getLine(node),
      unresolved_parts: ev.unresolved || [],
    });
  }
  return items;
}

module.exports = { tryExtractWebSocketLike };
