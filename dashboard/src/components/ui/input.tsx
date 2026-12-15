import type { InputHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export function Input({ className, type = "text", ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <input type={type} className={cn("flex h-10 w-full rounded-md border border-[#dfe3dc] bg-white px-3 py-2 text-sm shadow-sm transition-colors placeholder:text-[#92968f] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#336b52]/25 focus-visible:border-[#6e987d] disabled:cursor-not-allowed disabled:opacity-50", className)} {...props} />;
}
