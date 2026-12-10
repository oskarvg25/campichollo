const m = require('./model.cjs');
const URL = 'https://raw.githubusercontent.com/oskarvg25/campichollo/main/data/fuentes-viajes.json';
const TYPES = [
  ['viaje','Viajes y escapadas'],['camping','Campings'],['hotel','Hoteles'],['rural','Casas rurales'],
  ['apartamento','Apartamentos'],['vuelo','Vuelos'],['tren','Trenes'],['bus','Autobuses'],
  ['ferry','Ferris'],['crucero','Cruceros'],['coches','Alquiler de coches'],['ocio','Ocio'],
  ['restaurante','Restaurantes'],['alimentacion','Alimentación'],['gasolinera','Gasolineras'],
];
const ACCESS = {
  rss:['Canal del radar','El agente puede leer las publicaciones de este canal.'],
  datos_abiertos:['Registro integrado','El agente consulta el registro. No incluye plazas ni precios en directo.'],
  api_metadatos:['API integrada','El agente la usa para descubrir conjuntos de datos, no para consultar tarifas.'],
  metadatos_api:['Ficha de datos abiertos','El agente descubrió esta ficha, pero aún no consulta su contenido.'],
  manual:['Consulta manual','Abre la web para buscar o confirmar las condiciones.'],
  requiere_permiso:['Requiere permiso','Este portal no está autorizado para búsqueda automática.'],
  api_no_conectada:['API no conectada','Hay documentación, pero la aplicación no consulta esta API.'],
};
const known = new Set(TYPES.map(([k])=>k));
const PAIR = /^https:\/\/([a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,})(?::443)?(?=\/|\?|#|$)(?:[^\s\\\x00-\x1f]*)$/i;
const host = s => typeof s === 'string' && s.length<=1500 ? s.match(PAIR)?.[1]?.toLowerCase() || '' : '';
const provinceKey = s => {
  const x = m.norm(s).replace(/[^a-z0-9]/g,'');
  return ({
    alacant:'alicante',araba:'alava',baleares:'illesbalears',islasbaleares:'illesbalears',
    castello:'castellon',gerona:'girona',guipuzcoa:'gipuzkoa',lacoruna:'acoruna',
    lerida:'lleida',orense:'ourense',valencia:'valencia',vizcaya:'bizkaia',
  })[x]||x;
};
const stringList = x => Array.isArray(x)?x.filter(v=>typeof v==='string'&&v.length>0&&v.length<=120).slice(0,55):[];
function parseDirectory(raw) {
  if(!raw||raw.version!==1||!Array.isArray(raw.fuentes)||raw.fuentes.length===0||raw.fuentes.length>15000)throw Error('Formato de directorio incorrecto.');
  const items=new Map();
  for(const s of raw.fuentes) {
    if(!s||typeof s.id!=='string'||!s.id||s.id.length>120||typeof s.nombre!=='string'||!s.nombre.trim()||
        !host(s.url)||!Object.hasOwn(ACCESS,s.acceso))continue;
    const cats=stringList(s.categorias).filter(c=>known.has(c));
    if(!cats.length)continue;
    const id=s.id;
    items.set(s.url,{id,nombre:s.nombre.trim().slice(0,220),url:s.url,categorias:cats,zonas:stringList(s.zonas),
      provincias:stringList(s.provincias),acceso:s.acceso,
      integrado:s.integrado===true&&['rss','datos_abiertos','api_metadatos'].includes(s.acceso)});
  }
  if(!items.size||items.size<Math.max(1,raw.fuentes.length*.6))throw Error('El directorio no contiene suficientes fuentes válidas.');
  return {version:1,fuentes:[...items.values()]};
}
function sourceRank(item,region,province){
  const national=item.zonas.includes('*');
  const matchedRegion=region&&item.zonas.some(z=>m.sameRegion(z,region));
  const matchedProvince=province&&item.provincias.some(p=>provinceKey(p)===provinceKey(province));
  if(!region&&!province)return 1;
  if(matchedProvince)return 0;
  if(province&&item.provincias.length&&!matchedProvince)return -1;
  if(matchedRegion)return 1;
  if(national)return 2;
  return -1;
}
function chooseSources(items,{region='',province='',category='',text='',integratedOnly=false}={}) {
  const q=m.norm(text);
  const scope=region||(province?Object.keys(m.ZONES).find(r=>m.ZONES[r].some(p=>provinceKey(p)===provinceKey(province)))||'':'');
  return items
    .filter(x=>(!category||x.categorias.includes(category))&&(!integratedOnly||x.integrado)&&
      (!q||m.norm([x.nombre,host(x.url),...x.zonas,...x.provincias].join(' ')).includes(q)))
    .map(x=>[sourceRank(x,scope,province),x])
    .filter(([rank])=>rank>=0)
    .sort(([a,x],[b,y])=>a-b||Number(y.integrado)-Number(x.integrado)||x.nombre.localeCompare(y.nombre,'es'))
    .map(([,s])=>s);
}
function directoryZone(source) {
  if(source.provincias.length)return source.provincias.join(', ');
  if(source.zonas.includes('*'))return 'Toda España';
  return source.zonas.length?source.zonas.join(', '):'Zona no indicada';
}
module.exports={URL,TYPES,ACCESS,host,parseDirectory,chooseSources,directoryZone};
