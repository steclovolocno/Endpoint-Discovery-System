axios.get('/api/items', { params: { page: 1, limit: 10 } });
axios.post('/api/items', { name: 'test', value: 1 }, { headers: { 'X-Token': 'abc' } });
axios({
    url: '/api/config',
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    data: { enabled: true }
});
axios.delete('/api/items/42');
