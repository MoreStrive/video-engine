import dns from 'node:dns';

let installed = false;

// Remotion's render server binds 127.0.0.1, but Node downloads audio from "http://localhost:<port>".
// On machines where localhost resolves only to ::1 that download is refused, so pin localhost to IPv4.
// Called by runRender only; affects callback-style dns.lookup (what node:http uses) in this process.
export function pinLocalhostToIpv4(): void {
  if (installed) return;
  installed = true;
  const original = dns.lookup;
  const patched = (hostname: string, options: unknown, callback?: unknown) => {
    const host = hostname.toLowerCase() === 'localhost' ? '127.0.0.1' : hostname;
    return (original as (...a: unknown[]) => unknown)(host, options, callback);
  };
  Object.assign(patched, original); // keeps util.promisify.custom and other props
  (dns as { lookup: unknown }).lookup = patched;
}
