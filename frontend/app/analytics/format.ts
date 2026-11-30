// Universal currency & number formatter (safe on both server and client)
export function formatMoney(
  amount: number | string | undefined | null,
  currency: string | null = "₹"
): string {
  const num = typeof amount === "string" ? Number(amount) || 0 : amount || 0;
  const sym = currency === "INR" || !currency || currency === "₹" ? "₹" : `${currency} `;
  return `${sym}${num.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}
