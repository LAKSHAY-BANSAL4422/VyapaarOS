import Link from "next/link";
import { ArrowRight, Store } from "lucide-react";
import DemoVoice from "./voice";
import { DemoAnalytics } from "./demo-analytics";
import { API_INTERNAL_URL } from "../api-url";

export const dynamic = "force-dynamic";

type Sale = { date: string; amount: string };

export default async function Demo() {
  const response = await fetch(`${API_INTERNAL_URL}/api/demo/`, { cache: "no-store" });
  if (!response.ok) throw new Error("Preview unavailable");
  const business: {
    name: string;
    category: string;
    state: string;
    sales: Sale[];
    outstanding: string;
  } = await response.json();

  return (
    <div className="demo-dashboard dashboard">
      <div className="business-heading">
        <div>
          <p className="section-kicker">Fictional demo business</p>
          <h1>{business.name}</h1>
          <p>
            <Store size={15} />
            {business.category} · {business.state}
          </p>
        </div>
        <Link className="secondary-button modern-hover-btn" href="/register">
          <span>Create your workspace</span>
          <ArrowRight size={16} />
        </Link>
      </div>

      <DemoVoice
        latest={business.sales.at(-1) ?? null}
        outstanding={business.outstanding}
      />

      <DemoAnalytics
        sales={business.sales}
        outstanding={business.outstanding}
      />
    </div>
  );
}
