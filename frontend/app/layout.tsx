import type {ReactNode} from "react";
import Link from "next/link";
import {AudioLines, LayoutGrid} from "lucide-react";
import {ThemeToggle} from "./theme";
import Pwa from "./pwa";
import "@fontsource-variable/dm-sans";
import "./styles.css";

export const metadata = {title:"VyapaarOS AI",description:"Run your business by voice in English and Hindi."};

export default function Layout({children}:{children:ReactNode}) {
  return <html lang="en" suppressHydrationWarning><head><script dangerouslySetInnerHTML={{__html:
    "try{document.documentElement.dataset.theme=localStorage.theme||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')}catch{}"
  }}/></head><body>
    <header className="site-header"><Link className="brand" href="/" aria-label="VyapaarOS home">
      <span className="brand-mark"><AudioLines size={23} strokeWidth={2.3}/></span>VyapaarOS</Link>
      <nav aria-label="Main"><Link className="header-workspace" href="/workspace"><LayoutGrid size={16}/>My workspace</Link><ThemeToggle/></nav>
    </header><main>{children}</main><Pwa/></body></html>;
}
