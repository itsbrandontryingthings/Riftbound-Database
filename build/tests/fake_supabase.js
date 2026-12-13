const L=k=>JSON.parse(localStorage.getItem(k)||"null"), P=(k,v)=>localStorage.setItem(k,JSON.stringify(v));
const tok=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");
window.supabase = { createClient(){ let session = L("__sess"); const subs=[]; const emit=e=>subs.forEach(f=>f(e,session));
  const db = () => { const d = L("__db") || {collections:{}, shared_decks:[]}; d.shop_offers ||= []; return d; };
  function q(table){ const st={table, op:"select", f:[], lim:null, rows:null, cols:""};
    const run = () => { const d=db(); const uid=session&&session.user.id;
      if (table==="collections"){
        if(st.op==="upsert"){ st.rows.forEach(r=>d.collections[r.id]=Object.assign({counts:r.counts,decks:r.decks}, "wish" in r?{wish:r.wish}:{})); P("__db",d); return {error:null}; }
        const id=st.f.find(x=>x[0]==="id")[1]; return {data:d.collections[id]||null,error:null}; }
      if (table==="shared_decks"){
        if(!uid) return {data:null,error:{message:"not signed in"}};
        if(st.op==="upsert"){ const out=[]; for(const r of st.rows){ if(r.owner!==uid) return {error:{message:"rls"}}; let i=d.shared_decks.findIndex(x=>x.owner===r.owner&&x.deck_id===r.deck_id);
            if(i>=0) d.shared_decks[i]={...d.shared_decks[i],...r}; else { d.shared_decks.push({id:"s"+Math.random().toString(36).slice(2,8),share_token:tok(),...r}); i=d.shared_decks.length-1; } out.push(d.shared_decks[i]); }
          P("__db",d); return {data: st.cols ? out.map(r=>({deck_id:r.deck_id,share_token:r.share_token})) : null, error:null}; }
        // RLS: you can only read your own rows
        let rows=d.shared_decks.filter(r=>r.owner===uid).filter(r=>st.f.every(([k,v,t])=>t==="in"?v.includes(r[k]):r[k]===v));
        if(st.op==="select") return {data:st.lim?rows.slice(0,st.lim):rows,error:null};
        if(st.op==="delete"){ d.shared_decks=d.shared_decks.filter(r=>!rows.includes(r)); P("__db",d); return {error:null}; }
      }
      if (table==="shop_offers"){
        if(!uid) return {data:null,error:{message:"permission denied for table shop_offers"}};
        let rows=d.shop_offers.filter(r=>r.owner===uid).filter(r=>st.f.every(([k,v,t])=>t==="in"?v.includes(r[k]):r[k]===v));
        if(st.op==="select") return {data:rows.slice().reverse().slice(0,st.lim||1e9),error:null};
        if(st.op==="delete"){ d.shop_offers=d.shop_offers.filter(r=>!rows.includes(r)); P("__db",d); return {error:null}; }
      }
      return {data:null,error:null}; };
    const b = { select(c){st.cols=c||"*";return b}, eq(k,v){st.f.push([k,v]);return b}, in(k,v){st.f.push([k,v,"in"]);return b}, order(){return b}, limit(n){st.lim=n;return b},
      async maybeSingle(){return run()}, delete(){st.op="delete";return b}, upsert(rows){ st.op="upsert"; st.rows=[].concat(rows); st.cols=""; return b; },
      then(res,rej){ return Promise.resolve(run()).then(res,rej); } };
    return b; }
  return { from:q,
    async rpc(fn,args){
      if(fn==="make_offer"){ const d=db(), s=d.shared_decks.find(r=>r.share_token===args.p_token&&r.deck_id==="__shop__");
        if(!s) return {data:null,error:{message:"link"}};
        if(!String(args.p_name||"").trim()) return {data:null,error:{message:"name"}};
        if(!String(args.p_offer||"").trim()&&!(args.p_trade||[]).length) return {data:null,error:{message:"offer"}};
        if(!Array.isArray(args.p_items)||!args.p_items.length) return {data:null,error:{message:"items"}};
        const id="o"+Math.random().toString(36).slice(2,8), reply=tok(), now=new Date().toISOString();
        d.shop_offers.push({id,owner:s.owner,share_token:args.p_token,from_name:args.p_name.trim(),items:args.p_items.map(i=>({name:i.name,q:i.q})),offer:String(args.p_offer||"").trim(),trade:(args.p_trade||[]).map(i=>({name:i.name,q:i.q,id:i.id})),thread:[],status:"open",reply_token:reply,created_at:now,updated_at:now}); P("__db",d); return {data:reply,error:null}; }
      if(fn==="get_my_offers"){ const d=db(); return {data:d.shop_offers.filter(o=>args.p_replies.includes(o.reply_token)).map(o=>({reply_token:o.reply_token,list_name:(d.shared_decks.find(s=>s.share_token===o.share_token)||{}).name||null,list_token:o.share_token,from_name:o.from_name,items:o.items,trade:o.trade||[],offer:o.offer,thread:o.thread||[],status:o.status||"open",created_at:o.created_at,updated_at:o.updated_at})),error:null}; }
      if(fn==="offer_reply"||fn==="owner_reply"){ const d=db(), uid=session&&session.user.id;
        const o=fn==="offer_reply"?d.shop_offers.find(x=>x.reply_token===args.p_reply):d.shop_offers.find(x=>x.id===args.p_id&&x.owner===uid);
        if(!o) return {data:null,error:{message:"link"}}; if((o.status||"open")!=="open") return {data:null,error:{message:"closed"}};
        o.thread=o.thread||[]; const by=fn==="offer_reply"?"them":"owner", text=String(args.p_text||"").trim(), at=new Date().toISOString(), a=args.p_action;
        if(a==="reply"||a==="counter"){ if(!text&&!(args.p_trade||[]).length) return {data:null,error:{message:"offer"}}; o.thread.push({by,text,trade:args.p_trade||[],at}); }
        else if(a==="accept"){ if(by==="them"&&(o.thread[o.thread.length-1]||{}).by!=="owner") return {data:null,error:{message:"closed"}}; o.status="accepted"; o.thread.push({by,text:text||(by==="them"?"Accepted your counter offer.":"Accepted your offer."),at}); }
        else if(a==="decline"){ o.status="declined"; o.thread.push({by,text:text||"Declined your offer.",at}); }
        else if(a==="withdraw"){ o.status="withdrawn"; o.thread.push({by,text:"Withdrew the offer.",at}); }
        o.updated_at=at; P("__db",d); return {data:o.status,error:null}; }
      if(fn==="offer_revise"){ const d=db(), o=d.shop_offers.find(x=>x.reply_token===args.p_reply);
        if(!o) return {data:null,error:{message:"link"}}; if((o.status||"open")!=="open") return {data:null,error:{message:"closed"}};
        if(!Array.isArray(args.p_items)||!args.p_items.length) return {data:null,error:{message:"item"}};
        if(!String(args.p_offer||"").trim()&&!(args.p_trade||[]).length) return {data:null,error:{message:"offer"}};
        const at=new Date().toISOString(); o.thread=o.thread||[];
        o.thread.push({by:"them",text:String(args.p_text||"").trim()||"Revised the offer.",revised:true,was:{items:o.items,offer:o.offer,trade:o.trade||[]},at});
        o.items=args.p_items.map(i=>({name:i.name,q:i.q})); o.offer=String(args.p_offer||"").trim(); o.trade=(args.p_trade||[]).map(i=>({name:i.name,q:i.q,id:i.id})); o.updated_at=at; P("__db",d); return {data:"open",error:null}; }
      if(fn==="offer_delete_msg"||fn==="owner_delete_msg"){ const d=db(), uid=session&&session.user.id, mine=fn==="offer_delete_msg";
        const o=mine?d.shop_offers.find(x=>x.reply_token===args.p_reply):d.shop_offers.find(x=>x.id===args.p_id&&x.owner===uid);
        if(!o) return {data:null,error:{message:"link"}}; if((o.status||"open")!=="open") return {data:null,error:{message:"closed"}};
        o.thread=(o.thread||[]).filter(m=>!(m.by===(mine?"them":"owner")&&m.at===args.p_at&&!m.revised)); o.updated_at=new Date().toISOString(); P("__db",d); return {data:"open",error:null}; }
      if(fn.startsWith("rb_shared_")){ // shared collections: same rules as supabase_shared_collections.sql
        if(L("__noshc")) return {data:null,error:{message:"Could not find the function public."+fn,code:"PGRST202"}};   // SQL not run yet
        const d=db(), uid=session&&session.user.id; if(!uid) return {data:null,error:{message:"sign in first"}};
        d.shc ||= []; d.shm ||= {}; const err=m=>({data:null,error:{message:m}});
        const add=(a,x)=>{ const o={...(a||{})}; for(const [k,v] of Object.entries(x||{})){ if(typeof v!=="number"||k.length>40) continue; const n=Math.min(999,Math.max(0,(o[k]||0)+Math.max(-999,Math.min(999,Math.floor(v))))); if(n) o[k]=n; else delete o[k]; } return o; };
        const state=c=>({id:c.id,name:c.name,code:c.code,counts:{...c.counts},updated_at:c.updated_at,members:Object.entries(d.shm).filter(([,m])=>m.cid===c.id).sort((a,b)=>a[1].at-b[1].at).map(([u,m])=>({name:m.name,me:u===uid,mid:m.mid,counts:{...(m.counts||{})}}))});
        const mine=d.shm[uid], c=mine&&d.shc.find(x=>x.id===mine.cid), save=r=>{ P("__db",d); return {data:r,error:null}; };
        window.__shcCalls=(window.__shcCalls||[]).concat([fn]);
        if(fn==="rb_shared_get") return {data:c?state(c):null,error:null};
        if(fn==="rb_shared_create"||fn==="rb_shared_join"){
          if(mine) return err("already in a shared collection"); const me=String(args.p_member_name||"").trim(); if(!me||me.length>40) return err("your name must be 1 to 40 characters");
          if(fn==="rb_shared_create"){ const name=String(args.p_name||"").trim(); if(!name||name.length>60) return err("name must be 1 to 60 characters");
            const nc={id:tok(),name,code:Array.from(crypto.getRandomValues(new Uint8Array(8)),b=>"ABCDEFGHJKMNPQRSTUVWXYZ23456789"[b%31]).join(""),counts:add({},args.p_counts),updated_at:new Date().toISOString()};
            d.shc.push(nc); d.shm[uid]={cid:nc.id,name:me,at:Date.now(),mid:tok().slice(0,12),counts:add({},args.p_counts)}; return save(state(nc)); }
          const code=String(args.p_code||"").replace(/[^A-Za-z0-9]/g,"").toUpperCase(), jc=d.shc.find(x=>x.code===code); if(!jc) return err("no shared collection has that code");
          if(Object.values(d.shm).filter(m=>m.cid===jc.id).length>=6) return err("that shared collection is full (6 people)");
          const nt=add(jc.counts,args.p_counts), got={}; for(const [k,v] of Object.entries(nt)){ const g=v-(jc.counts[k]||0); if(g>0) got[k]=g; } d.shm[uid]={cid:jc.id,name:me,at:Date.now(),mid:tok().slice(0,12),counts:got}; jc.counts=nt; return save(state(jc)); }
        if(fn==="rb_shared_leave"){ if(!c) return {data:{},error:null}; const out={...c.counts}; delete d.shm[uid]; if(!Object.values(d.shm).some(m=>m.cid===c.id)) d.shc=d.shc.filter(x=>x!==c); return save(out); }
        if(!c) return err("not in a shared collection");
        if(fn==="rb_shared_apply"){ window.__shcApply=(window.__shcApply||[]).concat([args]); // whose cards: same split as supabase_shared_owners.sql
          const ms=Object.values(d.shm).filter(m=>m.cid===c.id), g=(m,k)=>(m.counts||{})[k]||0, pt=(m,k,v)=>{ m.counts={...(m.counts||{})}; if(v>0) m.counts[k]=v; else delete m.counts[k]; };
          for(const [k,v0] of Object.entries(args.p_delta||{})){ if(typeof v0!=="number"||k.length>40) continue; let dd=Math.max(-999,Math.min(999,Math.floor(v0))); if(!dd) continue;
            let w=(args.p_who||{})[k]; const t= w==="~" ? null : (ms.find(m=>m.mid===w) || mine); const tot=c.counts[k]||0;
            if(dd>0){ dd=Math.min(dd,999-tot); if(dd>0&&t) pt(t,k,g(t,k)+dd); continue; }
            let take=Math.min(-dd,tot); const un=Math.max(0,tot-ms.reduce((a,m)=>a+g(m,k),0));
            if(t){ const n=Math.min(g(t,k),take); pt(t,k,g(t,k)-n); take-=n; }
            take-=Math.min(un,take);
            for(const m of ms.filter(m=>m!==t).sort((a,b)=>g(b,k)-g(a,k))){ if(take<=0) break; const n=Math.min(g(m,k),take); pt(m,k,g(m,k)-n); take-=n; } }
          c.counts=add(c.counts,args.p_delta); c.updated_at=new Date().toISOString(); return save(state(c)); }
        if(fn==="rb_shared_rename"){ const name=String(args.p_name||"").trim(); if(!name||name.length>60) return err("name must be 1 to 60 characters"); c.name=name; return save(state(c)); }
        return {error:{message:"Could not find the function"}}; }
      if(fn!=="get_shared") return {error:{message:"no function"}}; const uid=session&&session.user.id; window.__rpcCalls=(window.__rpcCalls||0)+1;
      const rows=db().shared_decks.filter(r=>args.p_tokens.includes(r.share_token)).map(({owner,...r})=>({...r,is_mine:owner===uid})); return {data:rows,error:null}; },
    auth:{ onAuthStateChange(f){subs.push(f); setTimeout(()=>f("INITIAL_SESSION",session),0); return {data:{subscription:{unsubscribe(){}}}}},
      async signUp({email,password}){ const us=L("__users")||{}; if(us[email]) return {data:{},error:{message:"User already registered"}}; us[email]={password,id:"u-"+email.split("@")[0]}; P("__users",us); session={user:{id:us[email].id,email}}; P("__sess",session); emit("SIGNED_IN"); return {data:{session},error:null}},
      async signInWithPassword({email,password}){ const u=(L("__users")||{})[email]; if(!u||u.password!==password) return {error:{message:"Invalid login credentials"}}; session={user:{id:u.id,email}}; P("__sess",session); emit("SIGNED_IN"); return {data:{session},error:null}},
      async signOut(){ session=null; localStorage.removeItem("__sess"); emit("SIGNED_OUT"); return {error:null}} } };
} };
