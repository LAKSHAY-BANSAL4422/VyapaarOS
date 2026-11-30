import AccountForm from "../../account-form";

export const metadata = { robots:{index:false,follow:false}, referrer:"no-referrer" as const };
export default function Page() {
  return <section className="panel"><h1>Forgot password?</h1><p>Enter your username to request a password reset.</p><AccountForm action="forgot"/></section>;
}
