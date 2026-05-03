const wsUrl = 'wss://realtime.example.test/socket';
new WebSocket(wsUrl);

new WebSocket('wss://chat.example.test/v1/stream');

new EventSource('/api/events/stream');

const region = 'eu';
new WebSocket(`wss://${region}.example.test/feed`);
