import Link from "next/link";
import {
  ArrowRight,
  AudioLines,
  Keyboard,
  Mic,
  TrendingUp,
  ShieldCheck,
  Package,
} from "lucide-react";
import Waveform from "./waveform";

export default function Home() {
  return (
    <div className="landing-wrapper">
      <section className="landing">
        <div>
          <p className="section-kicker">
            <AudioLines size={18} /> Voice-first business workspace
          </p>
          <h1>
            Your business.<br />
            Your language.<br />
            <em>Your voice.</em>
          </h1>
          <p className="lead">
            Check stock, track sales, and prepare fiscal GST bills in English or
            Hindi. Speak directly to the same double-entry books you use to run
            your shop.
          </p>

          <div className="actions">
            <Link className="button btn-shimmer-sweep" href="/register">
              <span>Get started</span>
              <ArrowRight size={17} />
            </Link>
            <Link className="secondary-button" href="/login">
              Sign in
            </Link>
          </div>

          <div className="landing-pills-row">
            <span className="feature-pill">
              <ShieldCheck size={14} className="text-emerald" /> 20 Built-in Modules
            </span>
            <span className="feature-pill">
              <Package size={14} className="text-cyan" /> Batch & Expiry FIFO
            </span>
            <span className="feature-pill">
              <TrendingUp size={14} className="text-emerald" /> 28-Day Cash Forecasts
            </span>
          </div>
        </div>

        <aside className="store-preview sound-surface">
          <span className="sound-label">
            <Mic size={16} /> Voice-First AI Operating System
          </span>
          <h2>Speak. Manage.<br />Grow.</h2>
          <Waveform />
          <Link className="light-button" href="/register">
            <Keyboard size={16} />
            <span>Launch your workspace</span>
            <ArrowRight size={15} />
          </Link>
        </aside>
      </section>
    </div>
  );
}
