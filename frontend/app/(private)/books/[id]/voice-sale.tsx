"use client";
import {useEffect,useId,useRef,useState} from "react";
import {ArrowRight, AudioLines, ChevronDown, Globe, Keyboard, LoaderCircle, Mic, Square, Volume2} from "lucide-react";
import Waveform from "../../../waveform";

type SpeechSession={lang:string;interimResults:boolean;continuous:boolean;start:()=>void;abort:()=>void;
  onresult:((event:{results:ArrayLike<ArrayLike<{transcript:string}>>})=>void)|null;onerror:((event:{error:string})=>void)|null;onend:(()=>void)|null};
type SpeechWindow=Window&{SpeechRecognition?:new()=>SpeechSession;webkitSpeechRecognition?:new()=>SpeechSession};
type Payload=Record<string,unknown>;
type VoiceProps={interpret:(text:string,language:string,provider?:string)=>Promise<{proposal?:Payload;answer?:string;clarification?:string;navigate?:string;created?:string;pending_action?:Payload|null;agent?:string}>;
  preview?:(data:Payload)=>Promise<void>;finance:boolean;disabled:boolean;initialOpen?:boolean;language?:string;demo?:boolean;cloudBusiness?:number};

export default function VoiceSale({interpret,preview,finance,disabled,initialOpen=false,language,demo=false,cloudBusiness}:VoiceProps) {
  const [lang,setLang]=useState(language==="Hindi"||language==="हिन्दी"?"hi-IN":"en-IN");
  const [text,setText]=useState("");
  const [open,setOpen]=useState(initialOpen);
  const [listening,setListening]=useState(false);
  const [working,setWorking]=useState(false);
  const [recording,setRecording]=useState<File|null>(null);
  const [notice,setNotice]=useState("");
  const [answer,setAnswer]=useState("");
  const [agent,setAgent]=useState("");
  const [canSpeak,setCanSpeak]=useState(false);
  const [speaking,setSpeaking]=useState(false);
  const [ready,setReady]=useState(false);
  const input=useRef<HTMLInputElement>(null);
  const session=useRef<SpeechSession|null>(null);
  const mounted=useRef(false);
  const panelId=useId();
  const hi=lang==="hi-IN";
  function stopSpeaking() {
    if("speechSynthesis" in window){
      try{window.speechSynthesis.cancel();}catch{/* ignore */}
    }
    if(mounted.current)setSpeaking(false);
  }
  function speakAnswer(msg:string) {
    if(!("speechSynthesis" in window)||!msg.trim())return;
    stopSpeaking();
    const utterance=new SpeechSynthesisUtterance(msg);
    utterance.lang=lang;
    utterance.onstart=()=>{if(mounted.current)setSpeaking(true);};
    utterance.onend=()=>{if(mounted.current)setSpeaking(false);};
    utterance.onerror=()=>{if(mounted.current)setSpeaking(false);};
    try{
      setSpeaking(true);
      window.speechSynthesis.speak(utterance);
    }catch{
      if(mounted.current)setSpeaking(false);
    }
  }
  useEffect(()=>{
    mounted.current=true;
    setReady(true);
    setCanSpeak("speechSynthesis" in window);
    return ()=>{mounted.current=false;if("speechSynthesis" in window){try{window.speechSynthesis.cancel();}catch{}}
      if(session.current){session.current.onend=null;session.current.onerror=null;session.current.onresult=null;session.current.abort();}
    };
  },[]);
  function showInput() {
    setOpen(true);
    requestAnimationFrame(()=>input.current?.focus());
  }
  async function run(raw:string,provider?:string) {
    const command=raw.trim();if(!command||disabled||working)return;
    stopSpeaking();
    setWorking(true);setNotice("");setAnswer("");setAgent("");
    try {
      const result=await interpret(command,lang,provider);
      if(!mounted.current)return;
      if(result.agent)setAgent(result.agent);
      if(result.proposal&&preview)await preview(result.proposal);
      else if(result.answer){setAnswer(result.answer);if(result.pending_action){setText("");showInput();}}
      else {setNotice(result.clarification??"Try the command again.");showInput();}
    } catch(e) {if(mounted.current){setNotice(e instanceof Error?e.message:"Could not run the command.");showInput();}}
    finally {if(mounted.current)setWorking(false);}
  }
  async function transcribe(){
    if(!cloudBusiness)return;
    setWorking(true);setNotice("");setAnswer("");
    try{
      const session=await fetch("/api/session/",{cache:"no-store"});
      const {csrf}=await session.json();const data=new FormData();if(recording)data.set("audio",recording);
      const response=await fetch("/api/books/"+cloudBusiness+"/transcribe/",{method:"POST",headers:{"X-CSRFToken":csrf},body:data});
      const body=await response.json();if(!response.ok)throw Error(Object.values(body).flat().join(" "));
      setText(body.text);setNotice("Check the transcript, then run the command.");showInput();
    }catch(e){setNotice(e instanceof Error?e.message:"Transcription unavailable.");}finally{setWorking(false);}
  }
  function listen() {
    stopSpeaking();
    if(listening){session.current?.abort();return;}
    setNotice("");setAnswer("");
    const w=window as SpeechWindow;
    const Recognition=w.SpeechRecognition??w.webkitSpeechRecognition;
    if(!Recognition){setNotice("Speech recognition is unavailable in this browser. Type your command below.");showInput();return;}
    const r=new Recognition();session.current=r;r.lang=lang;r.interimResults=false;r.continuous=false;
    r.onresult=e=>{const transcript=e.results[0][0].transcript;setText(transcript);setOpen(true);void run(transcript);};
    r.onerror=e=>{if(e.error==="aborted")return;
      setNotice(e.error==="not-allowed"?"Microphone access was denied. Allow it in your browser or type below.":
        e.error==="no-speech"?"No speech was detected. Try again or type below.":"Speech recognition is unavailable. Try again or type below.");
      showInput();};
    r.onend=()=>{session.current=null;setListening(false);};
    try{r.start();setListening(true);}catch{setNotice("Could not start the microphone. Type your command below.");showInput();}
  }
  return <section className={"voice-console sound-surface"+(listening?" is-listening":"")} aria-label="Voice assistant">
    <div className="voice-art" aria-hidden="true"><Waveform/></div>
    <div className="voice-body"><span className="sound-label"><AudioLines size={17}/>Voice assistant</span>
      <h2>{hi?<>अपने व्यवसाय से<br/>पूछें।</>:<>Ask your<br/>business.</>}</h2>
      <p>{demo?(hi?"“पिछली बिक्री” या “ग्राहक बकाया” पूछें।":"Try saying “latest sale” or “customer dues”."):
        hi?"स्टॉक जाँचें या नकद बिक्री शुरू करें।":finance?"Check stock, review sales or start a cash sale.":"Check stock or start a cash sale."}</p></div>
    <div className="voice-controls"><button className="light-button" disabled={!ready||disabled||working} onClick={listen}
      aria-pressed={listening} title="Use your browser’s speech service">{listening?<Square size={16}/>:working?<LoaderCircle size={17}/>:<Mic size={17}/>}
      {listening?"Stop listening":working?"Working…":"Start speaking"}</button>
      <button className="ghost-button" onClick={()=>open?setOpen(false):showInput()} disabled={!ready||disabled||working||listening} aria-controls={open?panelId:undefined} aria-expanded={open}><Keyboard size={17}/>{open?"Hide keyboard":"Type a command"}</button>
      <label className="voice-language"><Globe size={15}/><select aria-label="Speech language" value={lang} disabled={working||listening||disabled}
        onChange={e=>{setLang(e.target.value);setAnswer("");setAgent("");setNotice("");}}><option value="en-IN">English</option><option value="hi-IN">हिन्दी / Hinglish</option><option value="ta-IN">தமிழ் (Tamil)</option><option value="te-IN">తెలుగు (Telugu)</option><option value="bn-IN">বাংলা (Bengali)</option><option value="mr-IN">मराठी (Marathi)</option><option value="gu-IN">ગુજરાતી (Gujarati)</option></select><ChevronDown size={13}/></label>
    </div>
    {listening&&<p role="status" className="voice-status">{hi?"सुन रहे हैं… ":"Listening… "}
      {demo?(hi?"“पिछली बिक्री” पूछें।":"Try “latest sale”."):finance?(hi?"“आज की बिक्री” पूछें।":"Try “sales today”."):
        hi?"“स्टॉक” के बाद उत्पाद का नाम कहें।":"Say “stock” followed by a product name."}</p>}
    {open&&<div id={panelId} className="voice-composer"><form onSubmit={e=>{e.preventDefault();void run(text);}}>
      <label><span>Business command</span><input ref={input} value={text} maxLength={500} disabled={disabled||working||listening}
        onChange={e=>{if(speaking)stopSpeaking();setText(e.target.value);setNotice("");setAnswer("");}} placeholder={demo?(hi?"पिछली बिक्री":"Latest sale"):hi?"स्टॉक TEA":"Stock TEA"}/></label>
      <button className="light-button" disabled={disabled||working||listening||!text.trim()}>Run command <ArrowRight size={15}/></button>
      {cloudBusiness&&<button type="button" className="ghost-button" disabled={disabled||working||listening||!text.trim()} onClick={()=>void run(text,"gemini")}>Ask Gemini AI</button>}</form>
      {!demo&&<div className="voice-chips" aria-label="Quick command examples">
        {(hi?[
          "आज 10 पैकेट चावल 100 रुपये बेचे",
          "Rahul ke naam 2000 udhaar likho",
          "stock reorder",
          "GST check",
          "daily briefing",
          "government schemes"
        ]:[
          "sell 2 TEA at 50",
          "Rahul ke naam 2000 udhaar likho",
          "expense 500 for electricity",
          "who owes me",
          "show reports",
          "business advice",
          "government schemes"
        ]).map(ex=><button key={ex} type="button" className="voice-chip" disabled={disabled||working||listening}
          onClick={()=>{stopSpeaking();setText(ex);requestAnimationFrame(()=>input.current?.focus());}}>{ex}</button>)}
      </div>}</div>}
    {cloudBusiness&&<details className="voice-upload"><summary>Transcribe a recording</summary><label>PCM WAV · up to 60 seconds<input type="file" accept=".wav,audio/wav" onChange={e=>setRecording(e.target.files?.[0]??null)}/></label>
      <button disabled={disabled||working||listening} onClick={transcribe}>Send recording to Gemini</button></details>}
    {notice&&<p className="voice-status" role="alert">{notice}</p>}
    {answer&&<div className="voice-answer">{agent&&<span className="sku-badge" style={{marginBottom:"0.4rem",display:"inline-block"}}>{agent}</span>}
      {/^\d\)/.test(answer.trim())?<ul className="voice-answer-list" role="status">{answer.split(/(?=\d\)\s)/).filter(Boolean).map((s,i)=><li key={i}>{s.replace(/^\d\)\s*/,"")}</li>)}</ul>
        :<p role="status">{answer}</p>}
      {canSpeak&&<div className="voice-answer-actions">
      {speaking?<button type="button" className="voice-stop-btn" onClick={stopSpeaking}><Square size={14}/>Stop speaking</button>:
        <button type="button" onClick={()=>speakAnswer(answer)}><Volume2 size={16}/>Read answer aloud</button>}
    </div>}</div>}
  </section>;
}
