import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Background from 'expo-background-task';
import * as Task from 'expo-task-manager';
import * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';
import m from './model.cjs';

const TASK = 'camping-daily-catalog-v1';
const CHANNEL = 'ofertas-camping';
export const START_URL = process.env.EXPO_PUBLIC_OFFERS_URL || 'https://raw.githubusercontent.com/oskarvg25/campichollo/main/data/offers.json';
const STARTER = m.parseFeed(require('../data/offers.json'));
const STARTER_HISTORY = m.parseHistory(require('../data/history.json'));
const BLANK = { prefs: { ...m.DEFAULT, url: START_URL }, feed:STARTER, archive:STARTER_HISTORY, syncedUrl:'', favs:[], seen:[], checkedAt:null };
let writes = Promise.resolve();
let refreshing;
const listeners = new Set();
export function subscribe(cb) { listeners.add(cb); return ()=>listeners.delete(cb); }
export async function readState(){
  try {
    const saved=JSON.parse(await AsyncStorage.getItem(m.KEY));
    if (saved && typeof saved==='object') return { ...BLANK, ...saved, prefs:{...BLANK.prefs,...saved.prefs,url:m.https(saved.prefs?.url)?saved.prefs.url:START_URL,...m.tripPrefs(saved.prefs||{})} };
  } catch(e) { /* Fresh install or storage could not be read; next write is handled by the UI. */ }
  return BLANK;
}
async function mutate(fn) {
  const operation = writes.then(async ()=>{
    const next=fn(await readState());
    await AsyncStorage.setItem(m.KEY,JSON.stringify(next));
    listeners.forEach(cb=>cb(next));
    return next;
  });
  writes=operation.catch(()=>{});
  return operation;
}
export function savePrefs(prefs){return mutate(s=>({...s,prefs:{...s.prefs,...prefs}}));}
export function toggleFavorite(offer){return mutate(s=>({...s,favs:s.favs.some(x=>x.id===offer.id)?s.favs.filter(x=>x.id!==offer.id):[offer,...s.favs]}));}
async function fetchJSON(url){
  const c=new AbortController();
  const t=setTimeout(()=>c.abort(),12000);
  try{
    const response=await fetch(url,{headers:{Accept:'application/json','Cache-Control':'no-cache'},signal:c.signal});
    if(!response.ok) throw Error('El servidor devolvió el código '+response.status+'.');
    return await response.json();
  } finally {clearTimeout(t);}
}

async function notify(matches) {
  if (!matches.length || !(await Notifications.getPermissionsAsync()).granted) return;
  await Promise.all(matches.slice(0,4).map(({event,offer})=>Notifications.scheduleNotificationAsync({
    identifier:event.id,
    content:{ title:event.type==='price_drop'?'Bajada: '+Math.round(event.percent)+' %':'Nueva oferta de viaje',
      body:offer.camping+' · '+offer.province+(offer.capacity?' · '+offer.capacity+' plazas':''),
      data:{offerId:offer.id}, sound:false },
    trigger:{channelId:CHANNEL}
  })));
}
function historyAddress(url,raw) {
  if (m.https(raw.historyUrl)) return raw.historyUrl;
  if (/\/offers\.json(?:\?.*)?$/.test(url)) return url.replace(/\/offers\.json(?:\?.*)?$/,'/history.json');
  return null;
}
export async function refresh() {
  if(refreshing) return refreshing;
  refreshing=(async()=>{
    const initial=await readState();
    const url=initial.prefs.url;
    if(!m.https(url)) throw Error('Configura primero la dirección HTTPS del catálogo.');
    const raw=await fetchJSON(url);
    const feed=m.parseFeed(raw);
    let alerts=[];
    const state=await mutate(current=>{
      if(current.prefs.url!==url) return current;
      const same=current.syncedUrl===url;
      if(same && current.feed && m.time(feed.generatedAt)<m.time(current.feed.generatedAt)) return current;
      alerts=m.selectAlerts(feed,same?current.feed:null,current.prefs,same?current.seen:[]);
      const archive = same ? current.archive : null;
      const byId=new Map(feed.offers.map(o=>[o.id,o]));
      return {...current,feed,archive,syncedUrl:url,checkedAt:new Date().toISOString(),
        seen:[...new Set([...(same?current.seen:[]),...feed.events.map(e=>e.id)])].slice(-1500),
        favs:current.favs.map(o=>byId.get(o.id)||o)};
    });
    try { await notify(alerts); } catch { /* Notification delivery must not invalidate an otherwise good sync. */ }
    if (state.syncedUrl===url){
      try {
        const embedded=raw.history;
        const path=historyAddress(url,raw);
        const archive=embedded?m.parseHistory(embedded):path?m.parseHistory(await fetchJSON(path)):null;
        if(archive) return await mutate(s=>s.syncedUrl===url?{...s,archive}:s);
      } catch { /* Keep the last offline history if the optional archive was unreachable. */ }
    }
    return state;
  })().finally(()=>{refreshing=null;});
  return refreshing;
}
export async function setAlerts(on) {
  if (!on) return savePrefs({alerts:false});
  if(Platform.OS==='android') await Notifications.setNotificationChannelAsync(CHANNEL,{
    name:'Ofertas y bajadas de precio', importance:Notifications.AndroidImportance.DEFAULT,
    vibrationPattern:[0,180],lightColor:'#4D9A78',
  });
  const a=await Notifications.getPermissionsAsync();
  const b=a.granted?a:await Notifications.requestPermissionsAsync();
  if(!b.granted) throw Error('Android no ha dado permiso para enviar avisos.');
  return savePrefs({alerts:true});
}
Notifications.setNotificationHandler({handleNotification:async()=>({
  shouldShowBanner:true,shouldShowList:true,shouldPlaySound:false,shouldSetBadge:false,
})});
Task.defineTask(TASK,async()=>{
  try {
    const s=await readState();
    if(m.https(s.prefs.url)) await refresh();
    return Background.BackgroundTaskResult.Success;
  } catch {return Background.BackgroundTaskResult.Failed;}
});
export async function enableBackground() {
  try {
    if(await Background.getStatusAsync()!==Background.BackgroundTaskStatus.Available) return false;
    if(!(await Task.isTaskRegisteredAsync(TASK))) await Background.registerTaskAsync(TASK,{minimumInterval:12*60});
    return true;
  } catch {return false;}
}
