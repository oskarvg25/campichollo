import AsyncStorage from '@react-native-async-storage/async-storage';
import d from './directory.cjs';

const KEY='@campichollo/sources/v1';
const SIZE=200;
const STARTER=d.parseDirectory(require('../data/fuentes-viajes.json'));
let fetching;
const chunkKey=i=>KEY+':'+i;

export async function readDirectory() {
  try {
    const meta=JSON.parse(await AsyncStorage.getItem(KEY));
    if(Number.isInteger(meta?.chunks)&&meta.chunks>0&&meta.chunks<=75&&typeof meta.checkedAt==='string'){
      const keys=Array.from({length:meta.chunks},(_,i)=>chunkKey(i));
      const results=new Map(await AsyncStorage.multiGet(keys));
      const fuentes=keys.flatMap(k=>{
        const values=JSON.parse(results.get(k)||'null');
        if(!Array.isArray(values))throw Error('No se pudo leer una parte del directorio.');
        return values;
      });
      return {data:d.parseDirectory({version:1,fuentes}),checkedAt:meta.checkedAt,local:true};
    }
  } catch { /* La copia de fábrica sigue disponible sin cobertura. */ }
  return {data:STARTER,checkedAt:null,local:true};
}

export function refreshDirectory() {
  if(fetching)return fetching;
  fetching=(async()=>{
    const c=new AbortController();
    const t=setTimeout(()=>c.abort(),15000);
    try {
      const res=await fetch(d.URL,{headers:{Accept:'application/json','Cache-Control':'no-cache'},signal:c.signal});
      if(!res.ok)throw Error('No se pudo descargar el directorio.');
      const raw=await res.text();
      if(raw.length>9000000)throw Error('El directorio supera el tamaño permitido.');
      const data=d.parseDirectory(JSON.parse(raw));
      const checkedAt=new Date().toISOString();
      const sets=[];
      for(let i=0;i<data.fuentes.length;i+=SIZE)sets.push([chunkKey(i/SIZE),JSON.stringify(data.fuentes.slice(i,i+SIZE))]);
      try {
        await AsyncStorage.multiSet([[KEY,JSON.stringify({chunks:sets.length,checkedAt})],...sets]);
        return {data,checkedAt,local:true};
      } catch {
        return {data,checkedAt,local:false};
      }
    } finally {clearTimeout(t);}
  })().finally(()=>{fetching=null;});
  return fetching;
}
