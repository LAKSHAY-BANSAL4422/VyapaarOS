// Requires playwright-core, local Edge, and the default development Compose stack.
const { chromium } = require("playwright-core");
const { execFileSync } = require("node:child_process");
const { randomUUID } = require("node:crypto");
const assert = require("node:assert/strict");

function localLink(email, route) {
  const message = execFileSync("docker", ["compose","exec","-T","api","python","manage.py","local_mail",email], {encoding:"utf8"});
  const link = message.split(/\s+/).find(word => word.startsWith("http://127.0.0.1:") && word.includes("/"+route+"#token="));
  assert(link, "Expected a local test message");
  return link;
}

async function run() {
  const browser = await chromium.launch({channel:"msedge"});
  try {
    const page = await browser.newPage({baseURL:"http://127.0.0.1:3000"});
    const username = "qa-" + randomUUID();
    const email = username + "@example.test";
    const oldPassword = "Orchard summer! " + randomUUID();
    const newPassword = "Winter markets! " + randomUUID();
    await page.goto("/register");
    await page.getByLabel("Username").fill(username);
    await page.getByLabel("Password", {exact:true}).fill(oldPassword);
    await page.getByRole("button", {name:"Create account"}).click();
    await page.getByRole("link", {name:"Account settings"}).click();
    await page.getByLabel("Recovery email").fill(email);
    await page.getByLabel("Current password").fill(oldPassword);
    await page.getByRole("button", {name:"Send verification email"}).click();
    await page.getByText(/Verification requested/).waitFor();
    await page.goto(localLink(email,"verify-email"));
    await page.getByRole("button", {name:"Verify email"}).click();
    await page.getByText(/Email verified/).waitFor();
    await page.goto("/account");
    await page.getByText("Verified address: "+email).waitFor();
    await page.getByRole("button",{name:"Sign out"}).click();
    await page.waitForURL("/");
    await page.goto("/login");
    await page.getByRole("link",{name:"Forgot password?"}).click();
    await page.waitForURL("**/forgot-password");
    await page.getByLabel("Username").fill(username);
    await page.getByRole("button",{name:"Request reset link"}).click();
    await page.getByText(/If this username/).waitFor({timeout:5000}).catch(async () => {
      const field = await page.locator('input[name="username"]').evaluate(el=>({length:el.value.length,validation:el.validationMessage}));
      throw new Error("Recovery request screen: " + await page.locator("main").innerText() + JSON.stringify(field));
    });
    await page.goto(localLink(email,"reset-password"));
    await page.getByLabel("New password",{exact:true}).fill(newPassword);
    await page.getByLabel("Confirm new password").fill(newPassword);
    await page.getByRole("button",{name:"Save new password"}).click();
    await page.getByText(/Password updated/).waitFor();
    await page.getByRole("link",{name:"Sign in",exact:true}).click();
    await page.waitForURL("**/login");
    await page.getByLabel("Username").fill(username);
    await page.getByLabel("Password",{exact:true}).fill(newPassword);
    await page.getByRole("button",{name:"Sign in"}).click();
    await page.waitForURL("**/workspace");
    console.log("Verified local email delivery, confirmation, password recovery and sign-in.");
  } finally {await browser.close();}
}
run().catch(error=>{console.error(error.message); process.exitCode=1;});
