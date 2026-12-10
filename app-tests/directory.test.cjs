const test=require('node:test');
const assert=require('node:assert/strict');
const d=require('../app-lib/directory.cjs');
const loc=(id,change={})=>({id,nombre:id,url:'https://example.com/'+encodeURIComponent(id),categorias:['camping'],
    zonas:['Cataluña'],provincias:['Tarragona'],acceso:'datos_abiertos',integrado:true,...change});

test('acepta el directorio real incluido en la APK sin conexión',()=>{
 const snapshot=d.parseDirectory(require('../data/fuentes-viajes.json'));
 assert.ok(snapshot.fuentes.length>=738);
 assert.ok(snapshot.fuentes.some(x=>x.zonas.includes('Ceuta')));
 assert.ok(snapshot.fuentes.some(x=>x.zonas.includes('Melilla')));
 const t=d.chooseSources(snapshot.fuentes,{category:'camping',region:'Cataluña',province:'Tarragona'});
 assert.ok(t.length>10);
 assert.ok(t.some(s=>s.integrado));
});
test('no abre esquemas inseguros, credenciales u hosts engañosos',()=>{
 for(const bad of ['http://example.com/','javascript:alert(1)','https://example.com@evil.com/','https://example.com\\evil.com/','https://127.0.0.1/','https://example.com:1337/x'])
  assert.equal(d.host(bad),'');
 assert.equal(d.host('https://datos.gob.es/es/catalogo?q=x'),'datos.gob.es');
 assert.throws(()=>d.parseDirectory({version:1,fuentes:[loc('f',{url:'file:///etc/passwd'})]}));
});
test('provincia prioriza la coincidencia local y mantiene cobertura regional y estatal',()=>{
 const items=[loc('z', {zonas:['*'],provincias:[],acceso:'manual',integrado:false}),
  loc('b',{provincias:[]}),loc('a'),loc('bad',{provincias:['Girona']})];
 assert.deepEqual(d.chooseSources(items,{province:'Tarragona',category:'camping'}).map(x=>x.id),['a','b','z']);
});
test('alias, texto y modo automático no convierten una ficha encontrada en integración',()=>{
 const alicante={zonas:['Comunitat Valenciana'],provincias:['Alacant']};
 const sources=d.parseDirectory({version:1,fuentes:[loc('Registro de vacaciones',alicante),
   loc('Ficha de vacaciones',{...alicante,acceso:'metadatos_api'})]}).fuentes;
 assert.equal(d.chooseSources(sources,{region:'Comunidad Valenciana',province:'Alicante',text:'VACACIONES',integratedOnly:true}).length,1);
 assert.equal(d.chooseSources(sources,{category:'vuelo'}).length,0);
 assert.equal(sources[1].integrado,false);
});
