const api = axios.create({
    baseURL: '/api/v3',
    headers: { 'X-Token': 'abc' },
});

api.get('/users');
api.post('/users', { name: 'a' }, { headers: { 'X-Trace': 't' } });
api.delete('/users/42');

const ext = axios.create({ baseURL: 'https://ext.example.test/svc' });
ext.get('/items?page=1');

const httpKy = ky.create({ prefixUrl: 'https://api.example.test/v1' });
httpKy.get('users');
httpKy.post('items', { json: { name: 'n' }, searchParams: { id: 1 } });

const g = got.extend({ prefixUrl: '/svc' });
g.put('records/1', { json: { x: 1 } });
