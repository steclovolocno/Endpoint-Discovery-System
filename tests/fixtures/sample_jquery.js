$.ajax({
    url: '/api/jq/ajax',
    type: 'POST',
    headers: { 'X-Custom': '1' },
    data: { foo: 'bar', baz: 1 }
});

$.get('/api/jq/get', { id: 7 });
$.post('/api/jq/post', { name: 'n' });
$.getJSON('/api/jq/json');

$http.get('/api/ng/list');
$http.post('/api/ng/save', { id: 1, name: 'x' });
