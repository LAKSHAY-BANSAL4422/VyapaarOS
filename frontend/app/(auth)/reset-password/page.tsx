import AccountForm from "../../account-form";

export const metadata = { robots:{index:false,follow:false}, referrer:"no-referrer" as const };
export default function Page() {
  return <section className="panel"><h1>Reset your password</h1><p>Choose a new password for your account.</p><AccountForm action="reset"/></section>;
}
