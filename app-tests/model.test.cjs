const assert=require('node:assert/strict');
const test=require('node:test');
const m=require('../app-lib/model.cjs');
const iso='2026-12-08T08:30:00Z';
const after='2026-12-09T08:30:00Z';
const future='2026-12-10T08:30:00Z';
const base=(extra={})=>({id:'campsite',title:'Bungalow familiar',camping:'Camping',province:'Bizkaia',region:'Euskadi',capacity:5,url:'https://example.com/condiciones',source:'Ficticio para test',...extra});
const event=(extra={})=>({id:'event-one',offerId:'campsite',type:'new',date:after,...extra});
const feed=(offers,events=[],generatedAt=iso)=>({version:1,generatedAt,offers,events});
test('solo valida alojamientos de camping con cinco plazas o más por unidad',()=>{
  assert.equal(m.goodOffer(base()),true);
  assert.equal(m.goodOffer(base({capacity:4})),false);
  assert.equal(m.goodOffer(base({capacity:'6'})),false);
  assert.equal(m.goodOffer(base({capacity:undefined})),false);
});
test('admite hoteles, vuelos y otros sin capacidad; rechaza tipos desconocidos',()=>{
  for(const category of ['hotel','vuelo','otros']) assert.equal(m.goodOffer(base({category,capacity:undefined})),true);
  assert.equal(m.goodOffer(base({category:'extraño',capacity:8})),false);
});
test('solo se admiten URL HTTPS sin credenciales',()=>{
  for(const url of ['ftp://bad.example','https://user:pass@bad.example','http://bad.example','https://bad.example/ text'])
    assert.equal(m.goodOffer(base({url})),false);
  assert.equal(m.https('https://raw.githubusercontent.com/user/repo/main/data/offers.json'),true);
});
test('los vacíos legítimos son válidos y un feed inválido no sustituye al caché',()=>{
  assert.equal(m.parseFeed(feed([])).offers.length,0);
  assert.throws(()=>m.parseFeed({version:2,generatedAt:iso,offers:[],events:[]}));
  assert.throws(()=>m.parseFeed(feed([base({capacity:3})])));
});
test('valida descuentos >= 10 %, sucesos y comercios',()=>{
  const parsed=m.parseFeed({...feed([base()], [
    event({type:'price_drop',percent:9.99}),
    event({id:'ok',type:'price_drop',percent:10}),
    event({id:'bad',type:'unknown'}),
  ]),partners:[{id:'p',name:'Comercio',category:'Ocio',province:'Bizkaia',region:'Euskadi',url:'https://example.com'}],reports:{totalDiscovered:1}});
  assert.deepEqual(parsed.events.map(e=>e.id),['ok']);
  assert.equal(parsed.partners.length,1);
  assert.equal(parsed.reports.totalDiscovered,1);
});
test('no avisa al instalar, al desactivar, al repetir, ni sobre caducadas o antiguas',()=>{
  const expired=base({id:'expired',expiresAt:iso});
  const old=feed([base()]);
  const next=feed([base(),expired], [
    event({id:'seen'}),event({id:'ancient',date:iso}),event({id:'expired',offerId:'expired'}),
    event({id:'wrong',offerId:'inexistent'}),event({id:'good'}),event({id:'future',date:'2027-01-01T00:00:00Z'}),
  ],after);
  const prefs={alerts:true,zone:'Bizkaia',zoneRegion:'País Vasco'};
  assert.deepEqual(m.selectAlerts(next,null,prefs,[],Date.parse(future)),[]);
  assert.deepEqual(m.selectAlerts(next,old,{...prefs,alerts:false},[],Date.parse(future)),[]);
  assert.deepEqual(m.selectAlerts(next,old,prefs,['seen'],Date.parse(future)).map(x=>x.event.id),['good']);
});
test('ordena prefiendo provincia, comunidad y después demás zonas',()=>{
  const home=base(), nearby=base({id:'close',province:'Gipuzkoa'}), away=base({id:'away',province:'Cantabria',region:'Cantabria'});
  const next=feed([away,nearby,home],[event({id:'away',offerId:'away'}),event({id:'close',offerId:'close'}),event({id:'home'})],after);
  assert.deepEqual(m.selectAlerts(next,feed([]),{alerts:true,zone:'Bizkaia',zoneRegion:'País Vasco'},[],Date.parse(future)).map(x=>x.event.id),['home','close','away']);
  assert.equal(m.matchZone(home,'País Vasco','Bizkaia'),true);
  assert.deepEqual(m.choices([home],'Euskadi').provinces,['Álava','Bizkaia','Gipuzkoa']);
});
test('el histórico retiene su información de informe aunque no tenga ofertas',()=>{
  assert.deepEqual(m.parseHistory({offers:[],events:[],reports:{totalDiscovered:0}}).reports,{totalDiscovered:0});
});
