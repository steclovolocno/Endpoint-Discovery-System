const prod = true;
fetch(prod ? '/api/v2/items' : '/api/v1/items');

const fallback = '/api/default';
const env = 'staging';
fetch((env === 'prod' ? '/api/prod' : '/api/staging') || fallback);

const url = preferEnv || '/api/fallback';
fetch(url);

axios.get(featureA ? '/api/featureA' : '/api/featureB');
