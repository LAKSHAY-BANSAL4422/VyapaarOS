import AccountForm from "../../account-form";

export const metadata = { robots:{index:false,follow:false}, referrer:"no-referrer" as const };
export default function Page() {
  return <section className="panel"><h1>Verify your email</h1><p>Confirm that you requested this address for your account.</p><AccountForm action="verify"/></section>;
}
