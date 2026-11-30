import type { MetadataRoute } from "next";
export default function manifest():MetadataRoute.Manifest {
  return {name:"VyapaarOS AI",short_name:"VyapaarOS",start_url:"/",display:"standalone",background_color:"#f8f7f2",
    theme_color:"#064e3b",icons:[192,512].map(size=>({src:"/icon-"+size+".png",sizes:size+"x"+size,type:"image/png",purpose:"any"}))};
}
