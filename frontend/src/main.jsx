import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {Search, ShieldCheck, Settings2, Sparkles, ExternalLink, Clock3, Globe2} from 'lucide-react';
import './style.css';

const API = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '');
const tabs = [['general','Web'],['news','News'],['images','Images'],['videos','Videos'],['files','Files']];

function getVideoEmbed(url){
  try {
    const u = new URL(url);
    if (u.hostname === 'youtu.be') return `https://www.youtube-nocookie.com/embed/${u.pathname.slice(1).split('/')[0]}`;
    if (u.hostname.endsWith('youtube.com')) {
      const id = u.searchParams.get('v') || u.pathname.match(/\/(?:shorts|embed|live)\/([^/?]+)/)?.[1];
      if (id) return `https://www.youtube-nocookie.com/embed/${id}`;
    }
    if (u.hostname.endsWith('vimeo.com')) {
      const id = u.pathname.match(/\/(?:video\/)?(\d+)/)?.[1];
      if (id) return `https://player.vimeo.com/video/${id}`;
    }
  } catch {}
  return '';
}

function App(){
  const [q,setQ]=useState(''); const [active,setActive]=useState('general'); const [results,setResults]=useState([]);
  const [meta,setMeta]=useState(null); const [loading,setLoading]=useState(false); const [dark,setDark]=useState(true); const [error,setError]=useState('');
  const search=async (e)=>{e?.preventDefault(); if(!q.trim()) return; setLoading(true);setError('');
    try{const r=await fetch(`${API}/api/search?q=${encodeURIComponent(q)}&category=${active}`);const raw=await r.text();let j;try{j=JSON.parse(raw)}catch{throw new Error(`The search server returned an unreadable response (HTTP ${r.status}). Check the backend deployment.`)}if(!r.ok)throw new Error(j.detail||`Search failed (HTTP ${r.status})`);setResults(j.data?.results||[]);setMeta(j);}catch(err){setError(err.message||'Could not connect to the search server. Check the backend URL and deployment.')}finally{setLoading(false)}
  };
  useEffect(()=>{document.documentElement.dataset.theme=dark?'dark':'light'},[dark]);
  return <div className="app">
    <header><div className="brand"><div className="logo">B</div><div><b>BHAKTI PRIVATE SEARCH</b><span>SEARCH THE WEB. KEEP IT PRIVATE.</span></div></div><div className="actions"><button onClick={()=>setDark(!dark)} title="Theme">◐</button><button title="Privacy"><ShieldCheck size={18}/></button><button title="Settings"><Settings2 size={18}/></button></div></header>
    <main>
      <section className={`hero ${results.length?'compact':''}`}><div className="eyebrow"><ShieldCheck size={15}/> SELF-HOSTED • NO SEARCH PROFILE</div><h1>Search the web.<br/><em>Keep it private.</em></h1>
      <form onSubmit={search} className="searchbox"><Search size={21}/><input autoFocus value={q} onChange={e=>setQ(e.target.value)} placeholder="Search privately..."/><button>Search</button></form>
      <div className="tabs">{tabs.map(([id,label])=><button className={active===id?'active':''} onClick={()=>setActive(id)} key={id}>{label}</button>)}</div></section>
      {loading&&<div className="status">Searching privately…</div>}
      {error&&<div className="error">{error}</div>}
      {meta&&<section className="results"><div className="resultbar"><span>{meta.data.number_of_results} results</span><span><Clock3 size={14}/> {meta.latency_ms} ms {meta.cached?'• cached':''}</span></div>
      {active==='videos' ? results.map((r,i)=>{
        const embed=getVideoEmbed(r.url);
        return <article className="result video-result" key={r.url+i}>
          <div className="domain"><Globe2 size={13}/> {r.domain}</div>
          {embed ? <div className="video-frame"><iframe src={embed} title={r.title} loading="lazy" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" allowFullScreen referrerPolicy="strict-origin-when-cross-origin"/></div> : r.thumbnail ? <a className="video-thumb" href={r.url} target="_blank" rel="noreferrer"><img src={r.thumbnail} alt="Video thumbnail"/><span>▶ Watch video</span></a> : null}
          <a href={r.url} target="_blank" rel="noreferrer"><h2>{r.title}</h2><ExternalLink size={15}/></a>
          <p>{r.content}</p><small>{r.engine} · <a href={r.url} target="_blank" rel="noreferrer">Open video</a></small>
        </article>
      }) : results.map((r,i)=><article className="result" key={r.url+i}><div className="domain"><Globe2 size={13}/> {r.domain}</div><a href={r.url} target="_blank" rel="noreferrer"><h2>{r.title}</h2><ExternalLink size={15}/></a><p>{r.content}</p><small>{r.engine}</small></article>) }
      {!results.length&&!loading&&<div className="empty">No results returned. Try a broader query.</div>}
      </section>}
      {!results.length&&!meta&&<section className="features"><div><Sparkles/><h3>Private by design</h3><p>Your browser talks to your server, not an advertising profile.</p></div><div><Search/><h3>Meta-search</h3><p>Query multiple configured engines through SearXNG.</p></div><div><ShieldCheck/><h3>Self-hosted</h3><p>Run the complete stack locally with Docker.</p></div></section>}
    </main><footer>Bhakti Private Search Engine · SearXNG-powered · Open architecture · <span>Search the web. Keep it private.</span></footer>
  </div>
}
createRoot(document.getElementById('root')).render(<App/>);
