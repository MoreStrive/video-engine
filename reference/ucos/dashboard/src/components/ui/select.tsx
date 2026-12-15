"use client";

import * as SelectPrimitive from "@radix-ui/react-select";
import { Check, ChevronDown, ChevronUp } from "lucide-react";
import { cn } from "@/lib/utils";

export type SelectOption = { value: string; label: string };

type SelectBoxProps = {
  value: string;
  onValueChange: (value: string) => void;
  options: SelectOption[];
  placeholder?: string;
  disabled?: boolean;
  className?: string;
  "aria-label"?: string;
};

export function SelectBox({ value, onValueChange, options, placeholder = "Chọn một mục", disabled, className, ...ariaProps }: SelectBoxProps) {
  const normalizedValue = value || "__empty__";
  const normalizedOptions = options.map((option) => option.value === "" ? { ...option, value: "__empty__" } : option);
  return (
    <SelectPrimitive.Root value={normalizedValue} onValueChange={(next) => onValueChange(next === "__empty__" ? "" : next)} disabled={disabled}>
      <SelectPrimitive.Trigger className={cn("flex h-10 w-full min-w-0 items-center justify-between gap-2 rounded-md border border-[#dfe3dc] bg-white px-3 py-2 text-left text-sm shadow-sm transition-colors focus:outline-none focus:ring-2 focus:ring-[#336b52]/25 focus:border-[#6e987d] disabled:cursor-not-allowed disabled:opacity-50", className)} {...ariaProps}>
        <SelectPrimitive.Value placeholder={placeholder} />
        <SelectPrimitive.Icon asChild><ChevronDown size={16} className="shrink-0 text-[#73786f]" /></SelectPrimitive.Icon>
      </SelectPrimitive.Trigger>
      <SelectPrimitive.Portal>
        <SelectPrimitive.Content position="popper" sideOffset={5} className="z-50 max-h-[var(--radix-select-content-available-height)] min-w-[var(--radix-select-trigger-width)] overflow-hidden rounded-md border border-[#e6e8e2] bg-white text-[#20231f] shadow-lg">
          <SelectPrimitive.ScrollUpButton className="flex h-7 items-center justify-center text-[#73786f]"><ChevronUp size={16} /></SelectPrimitive.ScrollUpButton>
          <SelectPrimitive.Viewport className="p-1">
            {normalizedOptions.map((option) => (
              <SelectPrimitive.Item key={option.value} value={option.value} className="relative flex cursor-default select-none items-center rounded-sm py-2 pl-8 pr-2 text-sm outline-none data-[highlighted]:bg-[#edf3ee] data-[highlighted]:text-[#28583f] data-[disabled]:pointer-events-none data-[disabled]:opacity-50">
                <span className="absolute left-2 flex size-4 items-center justify-center"><SelectPrimitive.ItemIndicator><Check size={14} /></SelectPrimitive.ItemIndicator></span>
                <SelectPrimitive.ItemText>{option.label}</SelectPrimitive.ItemText>
              </SelectPrimitive.Item>
            ))}
          </SelectPrimitive.Viewport>
          <SelectPrimitive.ScrollDownButton className="flex h-7 items-center justify-center text-[#73786f]"><ChevronDown size={16} /></SelectPrimitive.ScrollDownButton>
        </SelectPrimitive.Content>
      </SelectPrimitive.Portal>
    </SelectPrimitive.Root>
  );
}
