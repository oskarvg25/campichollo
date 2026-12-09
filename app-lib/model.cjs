const KEY = '@camping-familia/v1';
const DEFAULT = { url: '', zone: 'Bizkaia', zoneRegion: 'País Vasco', alerts: false };
const time = (v) => typeof v === 'string' ? Date.parse(v) : NaN;
const norm = v => typeof v === 'string' ? v.normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase() : '';
const https = v => typeof v === 'string' && /^https:\/\/[a-z\d][^\s]*$/i.test(v) && !/^https:\/\/[^/]*@/i.test(v);
const isLive = (o, now=Date.now()) => !o.expiresAt || time(o.expiresAt) >= now;
const OFFER_TYPES = [['camping','Campings'],['hotel','Hoteles'],['vuelo','Vuelos'],['otros','Otros']];
const offerType = o => o?.category || 'camping';
const offerTypeLabel = o => OFFER_TYPES.find(([key])=>key===offerType(o))?.[1] || 'Ofertas';
const goodOffer = o => !!o && typeof o.id === 'string' && typeof o.title === 'string' &&
  typeof o.camping === 'string' && typeof o.province === 'string' && typeof o.region === 'string' &&
  OFFER_TYPES.some(([key])=>key===offerType(o)) &&
  (offerType(o)!=='camping' || (Number.isInteger(o.capacity) && o.capacity >= 5)) && https(o.url);
const goodPartner = p => !!p && typeof p.id === 'string' && typeof p.name === 'string' &&
  typeof p.category === 'string' && typeof p.province === 'string' && typeof p.region === 'string' && https(p.url);
const goodEvent = ev => !!ev && typeof ev.id === 'string' && typeof ev.offerId === 'string' &&
  Number.isFinite(time(ev.date)) && (ev.type === 'new' || (ev.type === 'price_drop' && Number.isFinite(ev.percent) && ev.percent >= 10));
const uniqueById = es => Array.from(new Map(es.map(x => [x.id,x])).values());
function parseFeed(raw) {
  if (!raw || raw.version !== 1 || !Array.isArray(raw.offers) || !Array.isArray(raw.events) || !Number.isFinite(time(raw.generatedAt)))
    throw Error('El catálogo no tiene el formato esperado.');
  const offers = uniqueById(raw.offers.filter(goodOffer));
  if (raw.offers.length && !offers.length) throw Error('El catálogo no contiene ofertas válidas.');
  const partners = uniqueById(Array.isArray(raw.partners) ? raw.partners.filter(goodPartner) : []);
  const events = uniqueById(raw.events.filter(goodEvent));
  const history = raw.history && typeof raw.history === 'object' ? raw.history : null;
  return {version:1,generatedAt:raw.generatedAt,offers,partners,events,history,reports:raw.reports||null};
}
function parseHistory(raw) {
  if (!raw || typeof raw !== 'object') throw Error('El historial no tiene el formato esperado.');
  const offers = Array.isArray(raw.offers) ? raw.offers : Object.values(raw.offers || {});
  return { offers:uniqueById(offers.filter(goodOffer)), events:uniqueById((Array.isArray(raw.events)?raw.events:[]).filter(goodEvent)), reports:raw.reports||null };
}
function priority(o,prefs) {
  if (prefs.zone && norm(o.province) === norm(prefs.zone)) return 0;
  if (prefs.zoneRegion && sameRegion(o.region,prefs.zoneRegion)) return 1;
  return 2;
}
const regionCanon = v => {
  const x = norm(v);
  return x === 'euskadi' || x.includes('pais vasco') ? 'euskadi' :
    x === 'catalunya' || x === 'cataluna' ? 'cataluna' :
    x === 'galiza' || x === 'galicia' ? 'galicia' :
    x === 'comunitat valenciana' || x === 'comunidad valenciana' ? 'valencia' :
    x === 'principado de asturias' || x === 'asturias' ? 'asturias' :
    x === 'comunidad foral de navarra' || x === 'navarra' ? 'navarra' :
    x === 'comunidad de madrid' || x === 'madrid' ? 'madrid' :
    x === 'region de murcia' || x === 'murcia' ? 'murcia' :
    ['balears','illes balears','islas baleares','baleares'].includes(x) ? 'baleares' :
    ['canarias','islas canarias'].includes(x) ? 'canarias' : x;
};
const sameRegion=(a,b)=>regionCanon(a)===regionCanon(b);
function matchZone(o,region,province){
  return (!region || sameRegion(o.region,region)) && (!province || norm(o.province)===norm(province));
}
function selectAlerts(next, old, preferences, seenIds, now = Date.now()) {
  if (!old || !preferences.alerts) return [];
  const previous = new Set([...(seenIds || []),...old.events.map(x=>x.id)]);
  const oldTime = time(old.generatedAt);
  const loaded = new Map(next.offers.filter(o=>isLive(o,now)).map(o=>[o.id,o]));
  return next.events.filter(ev=>!previous.has(ev.id) && time(ev.date) > oldTime && time(ev.date) <= now + 5*60*1000 && loaded.has(ev.offerId))
    .map(event=>({event,offer:loaded.get(event.offerId)}))
    .sort((a,b)=>priority(a.offer,preferences)-priority(b.offer,preferences) || Number(b.event.type==='price_drop')-Number(a.event.type==='price_drop') || time(b.event.date)-time(a.event.date));
}
const ZONES = {
  'Andalucía':['Almería','Cádiz','Córdoba','Granada','Huelva','Jaén','Málaga','Sevilla'], 'Aragón':['Huesca','Teruel','Zaragoza'],
  'Asturias':['Asturias'], 'Cantabria':['Cantabria'], 'Castilla-La Mancha':['Albacete','Ciudad Real','Cuenca','Guadalajara','Toledo'],
  'Castilla y León':['Ávila','Burgos','León','Palencia','Salamanca','Segovia','Soria','Valladolid','Zamora'],
  'Cataluña':['Barcelona','Girona','Lleida','Tarragona'],'Comunidad Valenciana':['Alicante','Castellón','Valencia'],
  'Extremadura':['Badajoz','Cáceres'],'Galicia':['A Coruña','Lugo','Ourense','Pontevedra'],'Islas Baleares':['Illes Balears'],
  'Canarias':['Las Palmas','Santa Cruz de Tenerife'],'La Rioja':['La Rioja'],'Madrid':['Madrid'],'Murcia':['Murcia'],
  'Navarra':['Navarra'],'País Vasco':['Álava','Bizkaia','Gipuzkoa'],'Ceuta':['Ceuta'],'Melilla':['Melilla']
};
function choices(items,region='') {
  const regions = Object.keys(ZONES);
  for (const i of items) if (!regions.some(r=>sameRegion(r,i.region))) regions.push(i.region);
  const provinces = region ? [...(ZONES[regions.find(r=>sameRegion(r,region))] || [])] : Array.from(new Set(Object.values(ZONES).flat()));
  for (const i of items) if ((!region || sameRegion(i.region,region)) && !provinces.some(p=>norm(p)===norm(i.province))) provinces.push(i.province);
  return {regions:regions.sort((a,b)=>a.localeCompare(b,'es')),provinces:provinces.sort((a,b)=>a.localeCompare(b,'es'))};
}
module.exports={KEY,DEFAULT,OFFER_TYPES,offerType,offerTypeLabel,goodOffer,parseFeed,parseHistory,selectAlerts,priority,matchZone,choices,https,isLive,norm,time,uniqueById};
