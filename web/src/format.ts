export const number = (value: number) => new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 }).format(value);
export const gbps = (value: number) => `${number(value)} Gbps`;
export const percent = (value: number | null | undefined) => value == null ? '—' : `${number(value * 100)}%`;
export const signed = (value: number, scale = 1) => value > 0 ? `+${number(value * scale)}` : number(value * scale);
export const date = (value?: string | null) => value ? new Date(`${value.length === 7 ? `${value}-01` : value.slice(0, 10)}T12:00:00Z`)
  .toLocaleDateString('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' }) : '—';
export const title = (value: string) => value.replace(/[-_]/g, ' ').replace(/\b\w/g, char => char.toUpperCase());
