import React,{useState,useEffect} from 'react'
import {createRoot} from 'react-dom/client'
import './style.css'

type Ticket={id:number,title:string,status:string}
function App(){
 const [rows,set]=useState<Ticket[]>([]), [title,write]=useState(''), [q,query]=useState(''), [err,error]=useState('')
 async function load(method='GET',id?:number,data?:Partial<Ticket>){
   error('')
   try{
     if(method!=='GET'){
       const res=await fetch('/api/tickets'+(id?'/'+id:''),{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
       if(!res.ok) throw Error()
       if(method==='POST') write('')
     }
     const res=await fetch('/api/tickets?q='+encodeURIComponent(q))
     if(!res.ok) throw Error()
     set(await res.json())
   }catch{error('Запрос не выполнен. Обновите список перед повтором.')}
 }
 useEffect(()=>{load()},[])
 return <><header><small>СЛУЖБА ПОДДЕРЖКИ</small><h1>Система управления заявками</h1>В списке · {rows.length}</header>
 <form onSubmit={e=>{e.preventDefault();load('POST',undefined,{title})}}><input required maxLength={160} placeholder="Что нужно сделать?" value={title} onChange={e=>write(e.target.value)}/><button>Создать</button></form>
 <form onSubmit={e=>{e.preventDefault();load()}}><input placeholder="Поиск по названию" value={q} onChange={e=>query(e.target.value)}/><button className="secondary">Найти / обновить</button></form>
 <aside>{err}</aside>{rows.map(t=><article key={t.id}><span>№ {t.id}</span><b>{t.title}</b>
 <select aria-label="Статус" value={t.status} onChange={e=>load('PUT',t.id,{...t,status:e.target.value})}>{['Новая','В работе','Готово'].map(x=><option key={x}>{x}</option>)}</select>
 <button className="secondary" onClick={()=>{const s=prompt('Название',t.title);if(s?.trim())load('PUT',t.id,{...t,title:s})}}>Изменить</button>
 <button className="secondary" onClick={()=>confirm('Удалить заявку?')&&load('DELETE',t.id)}>Удалить</button></article>)}</>
}
createRoot(document.getElementById('root')!).render(<App/>)
