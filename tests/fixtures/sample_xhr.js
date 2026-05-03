var xhr = new XMLHttpRequest();
xhr.open('GET', '/api/legacy/data');
xhr.setRequestHeader('Accept', 'application/json');
xhr.send();

var x2 = new XMLHttpRequest();
x2.open('POST', '/api/legacy/save');
x2.send('{"a":1}');
