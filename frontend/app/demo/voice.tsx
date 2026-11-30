"use client";
import VoiceSale from "../(private)/books/[id]/voice-sale";

export default function DemoVoice({latest,outstanding}:{latest:{date:string;amount:string}|null;outstanding:string}) {
  return <VoiceSale demo disabled={false} finance={false} interpret={async(text,language)=>{
    const hi=language==="hi-IN"||/[\u0900-\u097f]/.test(text);
    const query=text.toLowerCase().trim().replace(/[?.!।]+$/,"").trim();
    if(["latest sale","last sale","पिछली बिक्री","आखिरी बिक्री"].includes(query))return {answer:latest?
      (hi?"पिछली बिक्री":"Latest sale")+" · ₹"+latest.amount+" · "+latest.date:(hi?"कोई बिक्री दर्ज नहीं है।":"No sales recorded.")};
    if(["customer dues","outstanding customer dues","ग्राहक बकाया","ग्राहकों का बकाया"].includes(query))return {answer:(hi?"ग्राहक बकाया":"Outstanding customer dues")+" · ₹"+outstanding};
    return {clarification:hi?"इस डेमो में “पिछली बिक्री” या “ग्राहक बकाया” पूछें।":"This read-only demo understands “latest sale” and “customer dues”."};
  }}/>;
}
