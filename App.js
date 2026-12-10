import React,{useEffect,useMemo,useRef,useState} from 'react';
import {AppState,ActivityIndicator,Alert,Image,Linking,Modal,Pressable,RefreshControl,ScrollView,Share,StatusBar,StyleSheet,Switch,Text,TextInput,View} from 'react-native';
import {SafeAreaProvider,SafeAreaView} from 'react-native-safe-area-context';
import model from './app-lib/model.cjs';
import directory from './app-lib/directory.cjs';
import {readDirectory,refreshDirectory} from './app-lib/directory-state';
import {enableBackground,readState,refresh,savePrefs,setAlerts,subscribe,toggleFavorite} from './app-lib/state';

const C={ink:'#193831',green:'#124539',leaf:'#2a6755',muted:'#4f675d',paper:'#f4f4e9',white:'#ffffff',line:'#d9e3da',sky:'#e8f1e7',amber:'#f3d9a1',ochre:'#79561e',error:'#8b3e31'};
const TABS=[['offers','Ofertas','⌂'],['favs','Guardadas','★'],['partners','Comercios','◇'],['reports','Informes','≡'],['settings','Ajustes','⚙']];
const CATEGORIES=['Ocio','Alimentación','Restaurantes','Gasolineras','Otros'];
const WINDOW=[['30','Últimos 30 días'],['90','Últimos 90 días'],['365','Últimos 365 días'],['all','Todo el historial']];
const dFmt=new Intl.DateTimeFormat('es-ES',{dateStyle:'medium',timeStyle:'short'});
const shortFmt=new Intl.DateTimeFormat('es-ES',{dateStyle:'medium'});
const moneyFmt=new Intl.NumberFormat('es-ES',{style:'currency',currency:'EUR',maximumFractionDigits:2});
const fmt=(x,short=false)=>Number.isFinite(model.time(x))?(short?shortFmt:dFmt).format(new Date(x)):'Sin fecha';
const euro=x=>Number.isFinite(x)?moneyFmt.format(x):null;
const buttonText=(checked)=>checked?'Quitar de guardadas':'Guardar oferta';
const EMPTY_SOURCES=[];
const PAGE_SIZE=24;
const safeOpen=url=>model.https(url)?Linking.openURL(url).catch(()=>Alert.alert('No se pudo abrir','Prueba de nuevo cuando tengas conexión.')):null;

function Button({title,onPress,subtle=false,disabled=false}) {
  return <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress} style={({pressed})=>[s.button,subtle&&s.buttonAlt,(pressed||disabled)&&s.dim]}><Text style={[s.buttonLabel,subtle&&s.buttonAltLabel]}>{title}</Text></Pressable>;
}
function Note({children}){return <Text style={s.note}>{children}</Text>;}
function Empty({title,body}){return <View style={s.empty}><Text style={s.cardTitle}>{title}</Text><Text style={s.body}>{body}</Text></View>;}
function Pill({title,amber=false}){return <View style={[s.pill,amber&&s.amber]}><Text style={[s.pillLabel,amber&&s.amberLabel]}>{title}</Text></View>;}
function Select({label,items,value,onChange,all='Todas las opciones',disabled=false,compact=false}){
  const [shown,setShown]=useState(false);
  const options=items.map(x=>typeof x==='string'?[x,x]:x);
  const selected=options.find(([x])=>model.norm(x)===model.norm(value))?.[1]||value||all;
  return <View style={[s.selectGroup,compact&&s.grow]}>
    <Text style={s.label}>{label}</Text>
    <Pressable accessibilityRole="button" accessibilityLabel={label+': '+selected} disabled={disabled}
      style={[s.select,disabled&&s.dim]} onPress={()=>setShown(true)}>
      <Text numberOfLines={1} style={s.selectText}>{selected}</Text><Text style={s.selectArrow}>▾</Text>
    </Pressable>
    <Modal visible={shown} animationType="slide" transparent onRequestClose={()=>setShown(false)}>
      <Pressable style={s.scrim} onPress={()=>setShown(false)} accessibilityLabel="Cerrar opciones"/>
      <View accessibilityViewIsModal style={s.sheet}>
       <View style={s.sheetTop}><Text style={s.cardTitle}>{label}</Text><Button subtle title="Cerrar" onPress={()=>setShown(false)}/></View>
       <ScrollView keyboardShouldPersistTaps="handled">
        {(all?[['',all],...options]:options).map(([v,title])=><Pressable key={v} accessibilityRole="radio" accessibilityState={{checked:v===value}}
          style={[s.option,v===value&&s.optionSelected]} onPress={()=>{setShown(false);onChange(v);}}>
          <Text style={s.optionText}>{title}</Text>{v===value&&<Text style={s.selectedMark}>✓</Text>}
        </Pressable>)}
       </ScrollView>
      </View>
    </Modal>
  </View>;
}
function ZonePick({region,province,onChange,items,preferred=false}){
  const options=useMemo(()=>model.choices(items,region),[items,region]);
  return <View style={s.filters}>
    <Select compact label={preferred?'Comunidad prioritaria':'Comunidad autónoma'} items={options.regions} value={region}
      all={preferred?'Sin prioridad por comunidad':'Toda España'} onChange={v=>onChange(v,'')}/>
    <Select compact label={preferred?'Provincia prioritaria':'Provincia'} items={options.provinces} value={province}
      all={preferred?'Sin prioridad por provincia':'Todas las provincias'} onChange={v=>onChange(region,v)}/>
  </View>;
}
const dateLabel=v=>v?v.split('-').reverse().join('/'):'';
const tripDraft=p=>({travelStart:dateLabel(p.travelStart),travelEnd:dateLabel(p.travelEnd),
  partySize:p.partySize==null?'':String(p.partySize),maxBudget:p.maxBudget==null?'':String(p.maxBudget).replace('.',',')});
function dateDraft(v){
  if(/^\d{4}-\d{2}-\d{2}$/.test(v.trim()))return dateLabel(v.trim());
  const d=v.replace(/[^\d]/g,'').slice(0,8);
  return [d.slice(0,2),d.slice(2,4),d.slice(4)].filter(Boolean).join('/');
}
function TravelFilters({prefs,onSave}){
  const applied=model.tripPrefs(prefs);
  const [draft,setDraft]=useState(null);
  const [error,setError]=useState('');
  const [saving,setSaving]=useState(false);
  const update=(k,v)=>{setError('');setDraft(d=>({...d,[k]:v}));};
  const set=async(next)=>{
    setSaving(true);
    try {await onSave(next);setDraft(null);setError('');}
    catch(e){setError(e.message||'No se guardaron los filtros.');}
    finally{setSaving(false);}
  };
  const summary=[
    applied.travelStart&&'Ida '+dateLabel(applied.travelStart),
    applied.travelEnd&&'Vuelta '+dateLabel(applied.travelEnd),
    applied.partySize&&(applied.partySize+' '+(applied.partySize===1?'viajero':'viajeros')),
    applied.maxBudget!==null&&'Hasta '+euro(applied.maxBudget)+' en total',
  ].filter(Boolean);
  return <View style={s.card}>
    <Text style={s.cardTitle}>Fechas, viajeros y presupuesto</Text>
    {!draft?<>
      <Text style={s.body}>{summary.length?summary.join(' · '):'Sin fechas, viajeros ni presupuesto máximo.'}</Text>
      <View style={s.filters}>
        <Button subtle title={summary.length?'Editar filtros':'Añadir filtros'} onPress={()=>{setError('');setDraft(tripDraft(applied));}}/>
        {!!summary.length&&<Button subtle title="Quitar filtros" disabled={saving} onPress={()=>set(model.TRIP_DEFAULT)}/>}
      </View>
    </>:<>
      <Note>Todos los campos son opcionales. En alojamientos, usa las fechas de entrada y salida.</Note>
      <View style={s.filters}>
        <View style={[s.selectGroup,s.grow]}><Text style={s.label}>Ida o entrada</Text>
          <TextInput accessibilityLabel="Fecha de ida o entrada" placeholder="DD/MM/AAAA" placeholderTextColor={C.muted} style={s.input}
            keyboardType="number-pad" value={draft.travelStart} onChangeText={v=>update('travelStart',dateDraft(v))}/></View>
        <View style={[s.selectGroup,s.grow]}><Text style={s.label}>Vuelta o salida</Text>
          <TextInput accessibilityLabel="Fecha de vuelta o salida" placeholder="DD/MM/AAAA" placeholderTextColor={C.muted} style={s.input}
            keyboardType="number-pad" value={draft.travelEnd} onChangeText={v=>update('travelEnd',dateDraft(v))}/></View>
      </View>
      <View style={s.filters}>
        <View style={[s.selectGroup,s.grow]}><Text style={s.label}>Viajeros</Text>
          <TextInput accessibilityLabel="Número de viajeros" placeholder="Ej. 5" placeholderTextColor={C.muted} style={s.input}
            keyboardType="number-pad" maxLength={2} value={draft.partySize} onChangeText={v=>update('partySize',v)}/></View>
        <View style={[s.selectGroup,s.grow]}><Text style={s.label}>Máximo total (€)</Text>
          <TextInput accessibilityLabel="Presupuesto máximo para todo el viaje en euros" placeholder="Ej. 650" placeholderTextColor={C.muted} style={s.input}
            keyboardType="decimal-pad" maxLength={12} value={draft.maxBudget} onChangeText={v=>update('maxBudget',v)}/></View>
      </View>
      <Note>El máximo es para el viaje completo. No se comparan precios por noche, por persona, «desde» ni importes sin confirmar.</Note>
      <View style={s.filters}>
        <Button title="Aplicar y guardar" disabled={saving} onPress={()=>{
          try{set(model.validateTripInput(draft));}catch(e){setError(e.message);}
        }}/>
        <Button subtle title="Cancelar" disabled={saving} onPress={()=>{setDraft(null);setError('');}}/>
      </View>
    </>}
    {!!error&&<Text style={s.warning} accessibilityLiveRegion="polite">{error}</Text>}
  </View>;
}
function OfferCard({o,saved,toggle,expired}) {
  const total=model.totalQuote(o);
  const price=euro(total?o.totalPrice:o.price);
  return <View style={s.card}>
    <View style={s.cardTop}>
      <View style={s.grow}>
        <Text style={s.kicker}>{o.province.toUpperCase()} · {o.camping}</Text>
        <Text style={s.cardTitle}>{o.title}</Text>
      </View>
      <Pressable accessibilityRole="button" accessibilityLabel={buttonText(saved)} hitSlop={4} onPress={()=>toggle(o)} style={s.star}>
        <Text style={[s.starText,saved&&s.starSaved]}>{saved?'★':'☆'}</Text>
      </Pressable>
    </View>
    <View style={s.pills}><Pill title={model.offerTypeLabel(o)}/>{Number.isInteger(o.capacity)&&<Pill title={o.capacity+' plazas por alojamiento'}/>}{o.familyDiscount&&<Pill amber title="Familias numerosas"/>}{expired&&<Pill amber title="Ya no disponible"/>}</View>
    {o.description ? <Text style={s.body}>{o.description}</Text>:null}
    <View style={s.metaBar}>
      <View style={s.grow}>
        {price ? <Text style={s.price}>{price}{total?' en total':o.priceUnit?' / '+o.priceUnit:''}</Text>:<Text style={s.label}>Consultar precio y disponibilidad</Text>}
        {total&&<Note>{o.partySize} {o.partySize===1?'viajero':'viajeros'} · {dateLabel(o.travelStart)} – {dateLabel(o.travelEnd)}</Note>}
        {!total&&price&&euro(o.previousPrice)&&o.previousPrice>o.price&&<Text style={s.former}>{euro(o.previousPrice)}</Text>}
        <Note>{o.expiresAt?'Hasta '+fmt(o.expiresAt,true)+' · ':''}{typeof o.source==='string'?o.source:'Fuente original'}</Note>
      </View>
      <Button title="Ver fuente ↗" subtle onPress={()=>safeOpen(o.url)}/>
    </View>
  </View>;
}
function SourceCard({source}){
  const [label,details]=directory.ACCESS[source.acceso];
  return <View style={s.card}>
    <View style={s.pills}><Pill title={label} amber={source.acceso==='requiere_permiso'}/></View>
    <Text style={s.cardTitle}>{source.nombre}</Text>
    <Note>{directory.directoryZone(source)} · {directory.host(source.url)}</Note>
    <Text style={s.body}>{details}</Text>
    <View style={s.alignStart}><Button title="Abrir fuente ↗" subtle onPress={()=>safeOpen(source.url)}/></View>
  </View>;
}
function SearchMode({mode,onChange}){
  return <View style={s.searchMode} accessibilityRole="tablist">
    {[['offers','Ofertas'],['sources','Dónde buscar']].map(([value,label])=><Pressable
      key={value} accessibilityRole="tab" accessibilityState={{selected:mode===value}} onPress={()=>onChange(value)}
      style={[s.segment,mode===value&&s.segmentOn]}>
      <Text style={[s.segmentLabel,mode===value&&s.segmentLabelOn]}>{label}</Text>
    </Pressable>)}
  </View>;
}
function PartnerCard({p}){
  return <View style={s.card}>
    <View style={s.pills}><Pill title={p.category}/>{p.association&&<Pill amber title={p.association}/>}</View>
    <Text style={s.cardTitle}>{p.name}</Text>
    <Text style={s.label}>{p.province} · {p.region}</Text>
    {p.description&&<Text style={s.body}>{p.description}</Text>}
    {p.expiresAt&&<Note>Hasta {fmt(p.expiresAt,true)}</Note>}
    <View style={s.alignStart}><Button title="Ver condiciones ↗" subtle onPress={()=>safeOpen(p.url)}/></View>
  </View>;
}
function Report({feed,archive,region,province,items,zoneChange,offerCategory,onCategory}){
  const [period,setPeriod]=useState('30');
  const now=Date.now();
  const after=period==='all'?-Infinity:now-Number(period)*86400000;
  const seen=new Map([...(archive?.offers||[]),...(feed?.offers||[])].map(o=>[o.id,o]));
  const events=model.uniqueById([...(archive?.events||[]),...(feed?.events||[])])
    .filter(x=>{
      const o=seen.get(x.offerId)||x;
      return model.time(x.date)>=after&&model.matchZone(o,region,province)&&(!offerCategory||model.offerType(o)===offerCategory);
    }).sort((a,b)=>model.time(b.date)-model.time(a.date));
  const discovery=events.filter(e=>e.type==='new').length;
  const drops=events.filter(e=>e.type==='price_drop').length;
  const history=archive?.reports||feed?.reports;
  const lastRun=history?.lastRun;
  const isNational=!region&&!province&&!offerCategory;
  return <>
    <ZonePick region={region} province={province} onChange={zoneChange} items={items}/>
    <Select label="Tipo de oferta" items={model.OFFER_TYPES} value={offerCategory} onChange={onCategory} all="Todos los tipos"/>
    <Select label="Periodo del informe" items={WINDOW} value={period} onChange={setPeriod} all={null}/>
    {!feed?<Empty title="Sin datos para el informe" body="El informe se completa cuando recibas el catálogo."/>:<>
      <View style={s.stats}>
        <View style={s.stat}><Text style={s.statValue}>{discovery}</Text><Text style={s.statLabel}>Nuevas ofertas</Text></View>
        <View style={s.stat}><Text style={s.statValue}>{drops}</Text><Text style={s.statLabel}>Bajadas ≥ 10 %</Text></View>
      </View>
      {isNational&&Number.isFinite(history?.totalDiscovered)&&<Note>{history.totalDiscovered} ofertas distintas archivadas desde el inicio. {history.runs} ejecuciones registradas.</Note>}
      {lastRun?.status==='verified_catalog_only'&&<Note>El catálogo incluye fichas comprobadas; aún no hay proveedores de tarifas automáticas configurados.</Note>}
      {lastRun?.status==='partial_error'&&<Note>La última ejecución encontró errores en algún proveedor. La cobertura puede ser parcial.</Note>}
      <Note>{archive?'Historial descargado y disponible sin conexión.':'Mostrando solo los sucesos del catálogo. El historial completo aún no está disponible.'}</Note>
      {events.length===0
        ?<Empty title="No hay cambios registrados" body="Prueba otro periodo o selecciona todas las provincias."/>
        :events.slice(0,100).map(e=><View style={s.event} key={e.id}>
          <Pill amber={e.type==='price_drop'} title={e.type==='new'?'Nueva oferta':'−'+Math.round(e.percent)+' %'}/>
          <Text style={s.eventTitle}>{seen.get(e.offerId)?.title || e.title || 'Oferta archivada'}</Text>
          <Note>{(seen.get(e.offerId)?.province||e.province||'')+' · '+fmt(e.date,true)}</Note>
        </View>)}
    </>}
  </>;
}

function Overview(){
  const [tab,setTab]=useState('offers');
  const [state,setState]=useState(null);
  const [region,setRegion]=useState('');
  const [province,setProvince]=useState('');
  const [category,setCategory]=useState('');
  const [offerCategory,setOfferCategory]=useState('');
  const [familyOnly,setFamilyOnly]=useState(false);
  const [query,setQuery]=useState('');
  const [loading,setLoading]=useState(false);
  const [problem,setProblem]=useState('');
  const [sourceDraft,setSourceDraft]=useState(null);
  const [searchMode,setSearchMode]=useState('offers');
  const [sourceList,setSourceList]=useState(null);
  const [directoryLoading,setDirectoryLoading]=useState(false);
  const [directoryProblem,setDirectoryProblem]=useState('');
  const [sourceCategory,setSourceCategory]=useState(null);
  const [sourceQuery,setSourceQuery]=useState('');
  const [onlyIntegrated,setOnlyIntegrated]=useState(false);
  const [sourcePage,setSourcePage]=useState(1);
  const lastDirectoryRequest=useRef(0);
  const lastRequest=useRef(0);
  const scroller=useRef(null);
  const sync=async(force=false)=>{
    if(!force&&Date.now()-lastRequest.current<5*60*1000)return;
    const local=await readState();
    if(!model.https(local.prefs.url))return;
    setLoading(true);setProblem('');lastRequest.current=Date.now();
    try {const next=await refresh();setState(next);}
    catch {setProblem(local.feed?'No se pudo actualizar. Mostramos la última copia guardada.':'No se pudo descargar el catálogo. Comprueba la conexión o la dirección en Ajustes.');}
    finally{setLoading(false);}
  };
  const syncDirectory=async(force=false)=>{
    if(!force&&Date.now()-lastDirectoryRequest.current<5*60*1000)return;
    lastDirectoryRequest.current=Date.now();
    setDirectoryLoading(true);setDirectoryProblem('');
    try {
      const current=await refreshDirectory();
      setSourceList(current);
      if(!current.local)setDirectoryProblem('Se ha actualizado, pero no se pudo guardar una copia sin conexión.');
    } catch {setDirectoryProblem('No se pudo actualizar. Mostramos la última copia disponible.');}
    finally{setDirectoryLoading(false);}
  };
  useEffect(()=>{
    let live=true;
    const un=subscribe(next=>live&&setState(next));
    readState().then(st=>{if(live){setState(st);sync(true);}});
    readDirectory().then(st=>{if(live){setSourceList(st);syncDirectory();}});
    enableBackground();
    const app=AppState.addEventListener('change',next=>{if(next==='active'){readState().then(st=>live&&setState(st));sync(false);syncDirectory(false);}});
    return ()=>{live=false;un();app.remove();};
  },[]);
  const offers=state?.feed?.offers||[];
  const partners=state?.feed?.partners||[];
  const prefs=state?.prefs||model.DEFAULT;
  const all=useMemo(()=>[...offers,...partners,...(state?.archive?.offers||[])],[state?.feed,state?.archive]);
  const allSaved=state?.favs||[];
  const hasSaved=id=>allSaved.some(x=>x.id===id);
  const trip=model.tripPrefs(prefs);
  const selected=useMemo(()=>offers.filter(o=>model.isLive(o)&&model.matchTrip(o,prefs)&&model.matchZone(o,region,province)&&(!offerCategory||model.offerType(o)===offerCategory)&&(!familyOnly||o.familyDiscount)&&(!query||model.norm([o.title,o.camping,o.province,o.description].filter(Boolean).join(' ')).includes(model.norm(query))))
    .sort((a,b)=>model.priority(a,prefs)-model.priority(b,prefs)||Number(!!b.familyDiscount)-Number(!!a.familyDiscount)||a.camping.localeCompare(b.camping,'es')),[offers,region,province,offerCategory,familyOnly,query,prefs]);
  const selectedPartners=partners.filter(p=>model.isLive(p)&&model.matchZone(p,region,province)&&(!category||model.norm(p.category)===model.norm(category)))
    .sort((a,b)=>model.priority(a,prefs)-model.priority(b,prefs)||a.name.localeCompare(b.name,'es'));
  const sourceType=sourceCategory??(directory.TYPES.some(([id])=>id===offerCategory)?offerCategory:'');
  const sources=sourceList?.data?.fuentes||EMPTY_SOURCES;
  const matchingSources=useMemo(()=>directory.chooseSources(sources,{region,province,category:sourceType,text:sourceQuery,integratedOnly:onlyIntegrated}),
    [sources,region,province,sourceType,sourceQuery,onlyIntegrated]);
  const zoneChange=(r,p)=>{setRegion(r);setProvince(p);setSourcePage(1);};
  const chooseOffer=v=>{setOfferCategory(v);setSourceCategory(null);setSourcePage(1);};
  const chosenMode=m=>{setSearchMode(m);setSourcePage(1);};
  const directoryMode=tab==='offers'&&searchMode==='sources';
  const go=t=>{setTab(t);scroller.current?.scrollTo({y:0,animated:false});};
  const showError=e=>Alert.alert('No se guardó',e?.message||'Prueba otra vez.');
  const toggle=o=>toggleFavorite(o).catch(showError);
  const staged=sourceDraft??prefs.url;

  return <SafeAreaView style={s.safe} edges={['top','bottom','left','right']}>
    <StatusBar barStyle="light-content" backgroundColor={C.green}/>
    <View style={s.header}>
      <View style={s.brand}><Image source={require('./app-assets/icon.png')} style={s.brandImage} accessibilityIgnoresInvertColors/><Text style={s.brandText}>Campichollo</Text></View>
      <Text style={s.tagline}>Escapadas en familia · campings, hoteles y vuelos</Text>
    </View>
    <ScrollView ref={scroller} style={s.scroll} contentContainerStyle={s.layout}
        keyboardShouldPersistTaps="handled" refreshControl={<RefreshControl colors={[C.green]} refreshing={directoryMode?directoryLoading:loading} onRefresh={()=>directoryMode?syncDirectory(true):sync(true)}/>}>
      {((tab==='offers'&&!directoryMode)||tab==='settings')&&<View style={s.status}>
        <Text style={s.statusText}>{state?.feed?'Catálogo: '+fmt(state.feed.generatedAt):'Aún no hay catálogo descargado'}</Text>
        {!!problem&&<Text style={s.warning} accessibilityLiveRegion="polite">{problem}</Text>}
        {state?.feed&&!state.checkedAt&&<Note>Copia inicial incluida en la APK. Vincula tu catálogo en Ajustes para recibir actualizaciones.</Note>}
        {state?.checkedAt&&state.syncedUrl!==prefs.url&&<Note>Copia guardada del catálogo anterior.</Note>}
        {state?.feed?.reports?.lastRun?.status==='verified_catalog_only'&&<Note>Promociones verificadas. No hay tarifas comerciales en directo conectadas.</Note>}
      </View>}
      {tab==='offers'&&<>
        <View style={s.sectionHead}><Text style={s.h1}>Busca una escapada</Text><Note>{prefs.zone?'Primero '+prefs.zone:prefs.zoneRegion?'Primero '+prefs.zoneRegion:'Toda España, sin zona prioritaria'}</Note></View>
        <SearchMode mode={searchMode} onChange={chosenMode}/>
        <ZonePick region={region} province={province} onChange={zoneChange} items={all}/>
        {searchMode==='offers'?<>
        <Select label="Tipo de oferta" items={model.OFFER_TYPES} value={offerCategory} onChange={chooseOffer} all="Todos los tipos"/>
        <TextInput accessibilityLabel="Buscar por alojamiento o localidad" placeholder="Alojamiento, destino o palabra clave" placeholderTextColor={C.muted} style={s.input} value={query} onChangeText={setQuery}/>
        <View style={s.switchRow}><Text style={s.switchLabel}>Solo descuentos para familias numerosas</Text><Switch accessibilityLabel="Solo descuentos para familias numerosas" value={familyOnly} onValueChange={setFamilyOnly} trackColor={{true:'#85ab92'}}/></View>
        <TravelFilters prefs={prefs} onSave={savePrefs}/>
        {selected.length>0?<><Note>{selected.length} {selected.length===1?'oferta':'ofertas'}. Verifica precio y disponibilidad al reservar.</Note>
          {selected.map(o=><OfferCard key={o.id} o={o} saved={hasSaved(o.id)} toggle={toggle}/>)}</>
         : state===null||loading&&!state.feed ? <ActivityIndicator color={C.green}/> :
         <Empty title={state?.feed?'No hay ofertas para esta búsqueda':'Configura el catálogo'} body={state?.feed
           ? model.anyTripFilter(trip)
             ? trip.maxBudget!==null
               ? 'No tenemos un precio total confirmado que encaje con estos filtros. Eso no significa que viajar cueste más: algunas fuentes no publican un total para compararlo.'
               : 'No tenemos ofertas que confirmen las fechas o el número de viajeros que has indicado. Prueba a cambiar o quitar los filtros.'
             : 'No hay ofertas verificadas para estos filtros. En campings solo se incluyen alojamientos de 5 plazas o más.'
           : 'Abre Ajustes, guarda la dirección del catálogo y sincroniza una vez para consultarlo después sin conexión.'}/>}
        </>:<>
          <Select label="Qué quieres buscar" items={directory.TYPES} value={sourceType}
             onChange={v=>{setSourceCategory(v);setSourcePage(1);}} all="Todos los tipos de viaje"/>
          <TextInput accessibilityLabel="Buscar por nombre, destino o web" placeholder="Nombre, destino o web" placeholderTextColor={C.muted} style={s.input}
            value={sourceQuery} onChangeText={v=>{setSourceQuery(v);setSourcePage(1);}} maxLength={120}/>
          <View style={s.switchRow}><Text style={s.switchLabel}>Solo fuentes que consulta el agente</Text>
            <Switch accessibilityLabel="Solo fuentes que consulta el agente" value={onlyIntegrated}
              onValueChange={v=>{setOnlyIntegrated(v);setSourcePage(1);}} trackColor={{true:'#85ab92'}}/></View>
          <View style={s.status}>
            <Text style={s.statusText}>{sources.length?sources.length+' fuentes en el directorio':'Cargando directorio'}</Text>
            <Note>{sourceList?.checkedAt?'Última descarga: '+fmt(sourceList.checkedAt):'Copia incluida en la aplicación, disponible sin cobertura.'}</Note>
            {!!directoryProblem&&<Text style={s.warning} accessibilityLiveRegion="polite">{directoryProblem}</Text>}
            {directoryLoading&&<Note>Buscando una versión más reciente…</Note>}
          </View>
          <Note>Aquí encuentras webs y registros. Fecha, viajeros y presupuesto se comprueban en «Ofertas» cuando la fuente publica datos suficientes. Para abrir las webs necesitas conexión.</Note>
          {!!sources.length&&<Text style={s.cardTitle}>{matchingSources.length} {matchingSources.length===1?'fuente':'fuentes'} para esta búsqueda</Text>}
          {matchingSources.slice(0,sourcePage*PAGE_SIZE).map(source=><SourceCard key={source.url} source={source}/>)}
          {matchingSources.length>sourcePage*PAGE_SIZE&&<Button title="Ver más fuentes" subtle onPress={()=>setSourcePage(p=>p+1)}/>}
          {!matchingSources.length&&(sources.length?<Empty title="Sin fuentes para estos filtros" body="Amplía la zona, cambia el tipo o desactiva «Solo fuentes que consulta el agente»."/>:<ActivityIndicator color={C.green}/>)}
        </>}
      </>}
      {tab==='favs'&&<>
        <Text style={s.h1}>Ofertas guardadas</Text>
        <Note>Se guardan en este móvil y se pueden consultar sin conexión.</Note>
        {allSaved.length?allSaved.map(o=><OfferCard key={o.id} o={o} saved toggle={toggle} expired={!model.isLive(o)||!!state?.feed&&!offers.some(x=>x.id===o.id)}/>)
        :<Empty title="Aún no tienes favoritas" body="Pulsa la estrella en una oferta para encontrarla aquí."/>}
      </>}
      {tab==='partners'&&<>
        <Text style={s.h1}>Comercios asociados</Text>
        <Note>Solo se muestran comercios con una asociación indicada por la fuente.</Note>
        <ZonePick region={region} province={province} onChange={zoneChange} items={all}/>
        <Select label="Tipo de comercio" items={[...new Set([...CATEGORIES,...partners.map(p=>p.category)])]} value={category} onChange={setCategory} all="Todos los tipos"/>
        {selectedPartners.length?selectedPartners.map(p=><PartnerCard key={p.id} p={p}/>)
          :<Empty title="Sin comercios verificados" body="El catálogo no tiene convenios publicados para estos filtros."/>}
      </>}
      {tab==='reports'&&<>
        <Text style={s.h1}>Informes de ofertas</Text>
        <Report feed={state?.feed} archive={state?.archive} region={region} province={province} items={all} zoneChange={zoneChange} offerCategory={offerCategory} onCategory={chooseOffer}/>
      </>}
      {tab==='settings'&&<>
        <Text style={s.h1}>Ajustes</Text>
        <View style={s.card}>
          <Text style={s.cardTitle}>Zona preferida</Text>
          <Note>Tu selección ordena las ofertas y los avisos. No se envía al catálogo.</Note>
          <ZonePick region={prefs.zoneRegion} province={prefs.zone} items={all} preferred
            onChange={(r,p)=>savePrefs({zoneRegion:r,zone:p}).catch(showError)}/>
        </View>
        <View style={s.card}>
          <View style={s.switchRow}><Text style={s.cardTitle}>Avisos de ofertas</Text>
            <Switch accessibilityLabel="Avisos de ofertas" value={prefs.alerts} onValueChange={v=>setAlerts(v).catch(showError)} trackColor={{true:'#85ab92'}}/></View>
          <Note>Solo nuevas ofertas y bajadas de al menos un 10 % que encajen con tus fechas, viajeros y presupuesto guardados. Hasta cuatro avisos por actualización, primero tu zona. Android puede aplazar la comprobación en segundo plano.</Note>
        </View>
        <View style={s.card}>
          <Text style={s.cardTitle}>Informe diario por Telegram</Text>
          <Note>Comparte los filtros actuales, incluidos fechas, viajeros y presupuesto guardados, con tu bot en privado y fija el mensaje allí. Repite al cambiarlos. No se comparten favoritos ni datos de tu cuenta.</Note>
          <Button title="Compartir filtros con Telegram" onPress={async()=>{
            const clean=v=>String(v||'').trim().slice(0,120);
            const filters={region:clean(region),province:clean(province),category:offerCategory,familyOnly,query:clean(query),priorityRegion:clean(prefs.zoneRegion),priorityProvince:clean(prefs.zone),...trip};
            try {await Share.share({title:'Filtros de Campichollo',message:'/campichollo_filtros '+JSON.stringify(filters)},{dialogTitle:'Envía los filtros a tu bot privado de Campichollo'});}catch(e){showError(e);}
          }}/>
        </View>
        <View style={s.card}>
          <Text style={s.cardTitle}>Dirección del catálogo JSON</Text>
          <Note>El catálogo se actualiza fuera del móvil. La última copia correcta se guarda para usarla sin cobertura.</Note>
          <TextInput accessibilityLabel="Dirección HTTPS del catálogo" placeholder="https://…/offers.json" placeholderTextColor={C.muted} style={s.input}
            value={staged} onChangeText={setSourceDraft} autoCorrect={false} autoCapitalize="none" inputMode="url"/>
          <Button title="Guardar y sincronizar" disabled={loading} onPress={async()=>{
            const url=staged.trim();
            if(!model.https(url)){Alert.alert('Dirección incorrecta','Introduce una dirección HTTPS válida.');return;}
            try{await savePrefs({url});setSourceDraft(null);await sync(true);}catch(e){showError(e);}
          }}/>
          <Button title={loading?'Actualizando…':'Actualizar ahora'} subtle disabled={loading||!model.https(prefs.url)} onPress={()=>sync(true)}/>
          {!!state?.checkedAt&&<Note>Última descarga correcta: {fmt(state.checkedAt)}.</Note>}
        </View>
      </>}
    </ScrollView>
    <View style={s.nav} accessibilityRole="tablist">
      {TABS.map(([id,label,mark])=><Pressable key={id} accessibilityRole="tab" accessibilityState={{selected:tab===id}} onPress={()=>go(id)}
        style={[s.navButton,tab===id&&s.navActive]}><Text style={[s.navIcon,tab===id&&s.navActiveText]}>{mark}</Text><Text style={[s.navLabel,tab===id&&s.navActiveText]}>{label}</Text></Pressable>)}
    </View>
  </SafeAreaView>;
}

export default function App(){return <SafeAreaProvider><Overview/></SafeAreaProvider>;}
const s=StyleSheet.create({
  safe:{flex:1,backgroundColor:C.green},header:{paddingHorizontal:20,paddingTop:15,paddingBottom:16,backgroundColor:C.green},
  brand:{flexDirection:'row',alignItems:'center',gap:8},brandImage:{width:38,height:38,borderRadius:10},brandText:{color:'#fff',fontSize:24,fontWeight:'900',letterSpacing:.1},
  tagline:{marginTop:4,color:'#d4e5d6',fontSize:12},scroll:{flex:1,backgroundColor:C.paper},
  layout:{padding:16,paddingBottom:23,gap:12},sectionHead:{gap:3},h1:{fontSize:24,fontWeight:'900',letterSpacing:-.35,color:C.ink},
  status:{borderRadius:13,borderWidth:1,borderColor:'#ccdcd0',backgroundColor:C.sky,paddingHorizontal:13,paddingVertical:9,gap:3},
  statusText:{fontSize:12,color:C.ink,fontWeight:'600'},warning:{fontSize:12,color:C.error,marginTop:4},dim:{opacity:.60},
  note:{color:C.muted,fontSize:12,lineHeight:17},body:{color:C.ink,fontSize:14,lineHeight:20},label:{fontSize:13,fontWeight:'600',color:C.muted},
  card:{padding:15,backgroundColor:C.white,borderColor:C.line,borderWidth:1,borderRadius:17,gap:9},
  empty:{padding:16,backgroundColor:'#eef1e5',borderColor:C.line,borderWidth:1,borderRadius:17,gap:6},
  cardTitle:{fontSize:17,fontWeight:'800',color:C.ink,lineHeight:23},kicker:{fontSize:11,color:C.leaf,fontWeight:'700',marginBottom:3},
  price:{color:C.ink,fontSize:19,fontWeight:'800'},former:{color:C.muted,textDecorationLine:'line-through',fontSize:12},
  grow:{flex:1},cardTop:{flexDirection:'row',alignItems:'flex-start',gap:6},star:{width:40,height:40,alignItems:'center',justifyContent:'center',backgroundColor:C.sky,borderRadius:13},
  starText:{color:C.green,fontSize:26,lineHeight:29},starSaved:{color:C.ochre},pills:{flexDirection:'row',flexWrap:'wrap',gap:6},
  pill:{backgroundColor:C.sky,borderRadius:40,paddingHorizontal:9,paddingVertical:5,alignSelf:'flex-start'},pillLabel:{color:C.green,fontSize:11,fontWeight:'700'},
  amber:{backgroundColor:C.amber},amberLabel:{color:C.ochre},metaBar:{flexDirection:'row',alignItems:'center',gap:8},
  button:{backgroundColor:C.green,paddingVertical:10,paddingHorizontal:12,borderRadius:11,minHeight:42,justifyContent:'center',alignItems:'center'},buttonLabel:{fontSize:13,color:C.white,fontWeight:'700',textAlign:'center'},
  buttonAlt:{backgroundColor:C.sky},buttonAltLabel:{color:C.green},alignStart:{alignItems:'flex-start'},
  filters:{flexDirection:'row',gap:8},selectGroup:{gap:4,minWidth:0},
  select:{minHeight:46,flexDirection:'row',alignItems:'center',paddingHorizontal:10,backgroundColor:C.white,borderColor:C.line,borderWidth:1,borderRadius:10,gap:3},
  selectText:{flex:1,fontSize:13,fontWeight:'700',color:C.ink},selectArrow:{color:C.green,fontSize:17},input:{minHeight:46,borderColor:C.line,borderWidth:1,borderRadius:10,backgroundColor:C.white,paddingHorizontal:11,color:C.ink,fontSize:14},
  switchRow:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',gap:10},switchLabel:{flex:1,color:C.ink,fontSize:13,fontWeight:'600'},
  scrim:{flex:1,backgroundColor:'#10282080'},sheet:{paddingHorizontal:18,paddingTop:15,paddingBottom:28,maxHeight:'68%',backgroundColor:C.white,borderTopLeftRadius:20,borderTopRightRadius:20},
  sheetTop:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',paddingBottom:8},option:{flexDirection:'row',justifyContent:'space-between',alignItems:'center',paddingHorizontal:10,minHeight:47,borderBottomWidth:1,borderColor:C.line},
  optionSelected:{backgroundColor:C.sky,borderRadius:8},optionText:{fontSize:15,color:C.ink},selectedMark:{color:C.green,fontWeight:'800',fontSize:19},
  stats:{flexDirection:'row',gap:8},stat:{flex:1,backgroundColor:C.sky,borderRadius:14,padding:12},statValue:{fontSize:26,fontWeight:'900',color:C.green},statLabel:{fontSize:12,fontWeight:'600',color:C.ink},
  event:{backgroundColor:C.white,borderRadius:12,padding:10,borderWidth:1,borderColor:C.line,gap:4},eventTitle:{fontSize:14,fontWeight:'700',color:C.ink},
  searchMode:{flexDirection:'row',borderRadius:13,backgroundColor:C.sky,padding:4,gap:4},
  segment:{flex:1,borderRadius:10,minHeight:44,alignItems:'center',justifyContent:'center',paddingHorizontal:6},
  segmentOn:{backgroundColor:C.green},segmentLabel:{fontSize:14,fontWeight:'800',color:C.green},segmentLabelOn:{color:C.white},
  nav:{flexDirection:'row',backgroundColor:C.green,paddingTop:6,paddingHorizontal:5,paddingBottom:4,gap:3},
  navButton:{flex:1,alignItems:'center',justifyContent:'center',minHeight:45,paddingHorizontal:1,borderRadius:11},
  navActive:{backgroundColor:'#d8ebd9'},navIcon:{color:'#d7e9d8',fontSize:19,lineHeight:22},navLabel:{color:'#e4f0e2',fontSize:10,fontWeight:'700'},navActiveText:{color:C.green},
});
