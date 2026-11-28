// Money display and input helpers. Amounts are integer paise everywhere (never floats);
// these only format for display and turn a typed whole-rupee amount into paise.

// Mirrors the backend cap (backend/app/api/schemas.py MAX_LIMIT_PAISE): ₹10 crore.
export const MAX_LIMIT_PAISE = 10_000_000_000;

function groupIndian(digits: string): string {
  // Indian grouping: last three digits, then pairs. 12345678 -> 1,23,45,678
  if (digits.length <= 3) return digits;
  const lastThree = digits.slice(-3);
  let rest = digits.slice(0, -3);
  const pairs: string[] = [];
  while (rest.length > 2) {
    pairs.unshift(rest.slice(-2));
    rest = rest.slice(0, -2);
  }
  if (rest) pairs.unshift(rest);
  return `${pairs.join(",")},${lastThree}`;
}

/** 12345600 -> "₹1,23,456"; 150050 -> "₹1,500.50"; -50000 -> "-₹500". */
export function formatINR(paise: number): string {
  if (!Number.isSafeInteger(paise)) {
    throw new RangeError(`formatINR expects integer paise, got ${paise}`);
  }
  const sign = paise < 0 ? "-" : "";
  const abs = Math.abs(paise);
  const rupees = Math.floor(abs / 100);
  const rest = abs % 100;
  const fraction = rest === 0 ? "" : `.${String(rest).padStart(2, "0")}`;
  return `${sign}₹${groupIndian(String(rupees))}${fraction}`;
}

/**
 * Parse a typed whole-rupee amount ("1500", "1,500", " 2000 ") into integer paise.
 * Returns null for anything else: decimals, negatives, letters, empty, or above the cap.
 */
export function wholeRupeesToPaise(input: string): number | null {
  const cleaned = input.trim().replaceAll(",", "");
  if (!/^\d+$/.test(cleaned)) return null;
  const rupees = Number(cleaned);
  if (!Number.isSafeInteger(rupees)) return null;
  const paise = rupees * 100;
  if (!Number.isSafeInteger(paise) || paise > MAX_LIMIT_PAISE) return null;
  return paise;
}
