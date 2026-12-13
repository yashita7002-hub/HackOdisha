"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import clsx from "clsx";
import { X } from "lucide-react";
import { SUGGESTIONS } from "../suggestions";

const MAX_MEDICINES = 6;
const MAX_SUGGESTIONS = 8;
const AUTOCOMPLETE_DEBOUNCE_MS = 250;

interface MedicineInputProps {
  medicines: string[];
  onChange: (next: string[]) => void;
  disabled?: boolean;
  inputRef?: React.RefObject<HTMLInputElement | null>;
}

export function MedicineInput({
  medicines,
  onChange,
  disabled = false,
  inputRef: externalInputRef,
}: MedicineInputProps) {
  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [isOpen, setIsOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);

  const internalInputRef = useRef<HTMLInputElement>(null);
  const inputRef = externalInputRef ?? internalInputRef;
  const inputId = useId();
  const listboxId = useId();

  const atLimit = medicines.length >= MAX_MEDICINES;
  const isInputDisabled = disabled || atLimit;

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQuery(query.trim());
    }, AUTOCOMPLETE_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [query]);

  const filteredSuggestions = useMemo(() => {
    const normalizedAdded = new Set(medicines.map((m) => m.toLowerCase()));
    const term = debouncedQuery.toLowerCase();
    if (!term) return [];

    const startsWith: string[] = [];
    const contains: string[] = [];

    for (const item of SUGGESTIONS) {
      const lower = item.toLowerCase();
      if (normalizedAdded.has(lower)) continue;
      if (lower.startsWith(term)) {
        startsWith.push(item);
      } else if (lower.includes(term)) {
        contains.push(item);
      }
    }

    return [...startsWith, ...contains].slice(0, MAX_SUGGESTIONS);
  }, [debouncedQuery, medicines]);

  const effectiveActiveIndex =
    activeIndex >= 0 && activeIndex < filteredSuggestions.length
      ? activeIndex
      : -1;

  function addMedicine(raw: string) {
    const trimmed = raw.trim();
    if (!trimmed) return;
    if (medicines.length >= MAX_MEDICINES) return;

    const exists = medicines.some(
      (item) => item.toLowerCase() === trimmed.toLowerCase()
    );
    if (exists) {
      setQuery("");
      setDebouncedQuery("");
      setIsOpen(false);
      return;
    }

    onChange([...medicines, trimmed]);
    setQuery("");
    setDebouncedQuery("");
    setIsOpen(false);
    setActiveIndex(-1);
  }

  function removeMedicine(indexToRemove: number) {
    onChange(medicines.filter((_, idx) => idx !== indexToRemove));
    inputRef.current?.focus();
  }

  function handleInputChange(value: string) {
    if (value.includes(",")) {
      const parts = value.split(",");
      const nextList = [...medicines];
      for (let i = 0; i < parts.length - 1; i += 1) {
        const candidate = parts[i].trim();
        if (
          candidate &&
          nextList.length < MAX_MEDICINES &&
          !nextList.some((m) => m.toLowerCase() === candidate.toLowerCase())
        ) {
          nextList.push(candidate);
        }
      }
      if (nextList.length !== medicines.length) {
        onChange(nextList);
      }
      const remainder = parts[parts.length - 1] ?? "";
      setQuery(remainder);
      setIsOpen(remainder.trim().length > 0);
      return;
    }

    setQuery(value);
    setIsOpen(value.trim().length > 0);
    setActiveIndex(-1);
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      if (filteredSuggestions.length > 0) {
        e.preventDefault();
        setIsOpen(true);
        setActiveIndex(() =>
          effectiveActiveIndex < filteredSuggestions.length - 1
            ? effectiveActiveIndex + 1
            : 0
        );
      }
      return;
    }

    if (e.key === "ArrowUp") {
      if (filteredSuggestions.length > 0) {
        e.preventDefault();
        setIsOpen(true);
        setActiveIndex(() =>
          effectiveActiveIndex > 0
            ? effectiveActiveIndex - 1
            : filteredSuggestions.length - 1
        );
      }
      return;
    }

    if (e.key === "Escape") {
      setIsOpen(false);
      setActiveIndex(-1);
      return;
    }

    if (e.key === "Enter") {
      e.preventDefault();
      if (
        isOpen &&
        effectiveActiveIndex >= 0 &&
        filteredSuggestions[effectiveActiveIndex]
      ) {
        addMedicine(filteredSuggestions[effectiveActiveIndex]);
      } else if (query.trim()) {
        addMedicine(query);
      }
      return;
    }

    if (e.key === "Backspace" && query === "" && medicines.length > 0) {
      e.preventDefault();
      onChange(medicines.slice(0, -1));
    }
  }

  const showDropdown =
    isOpen && !isInputDisabled && filteredSuggestions.length > 0;

  return (
    <div className="w-full">
      <div className="mb-2 flex items-center justify-between gap-2">
        <label
          htmlFor={inputId}
          className="text-[12px] font-medium uppercase tracking-wider text-muted"
        >
          Medicines
        </label>
        <span
          className="text-[12px] font-medium tabular-nums text-muted"
          aria-live="polite"
        >
          {medicines.length} / {MAX_MEDICINES}
        </span>
      </div>

      <div className="relative">
        <div
          className={clsx(
            "min-h-[58px] rounded-[14px] border bg-white p-2.5 shadow-sm transition-colors duration-150",
            "border-hairline hover:border-hairline-strong focus-within:border-accent focus-within:outline-2 focus-within:outline-accent focus-within:outline-offset-2",
            isInputDisabled && "bg-surface-sunk"
          )}
          onClick={() => {
            if (!isInputDisabled) {
              inputRef.current?.focus();
            }
          }}
        >
          <div className="flex flex-wrap items-center gap-2">
            {medicines.map((medicine, index) => (
              <span
                key={`${medicine.toLowerCase()}-${index}`}
                className="chip-enter inline-flex min-h-[36px] items-center gap-1 rounded-full border border-accent-border bg-accent-tint pl-3 pr-1.5 py-1 text-[14px] font-medium text-accent transition-colors duration-150 hover:border-hairline-strong"
              >
                <span>{medicine}</span>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    removeMedicine(index);
                  }}
                  disabled={disabled}
                  aria-label={`Remove ${medicine}`}
                  className="inline-flex h-11 w-11 -my-2 -mr-2 items-center justify-center rounded-full text-muted transition-colors duration-150 hover:bg-accent-tint hover:text-ink focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-1 disabled:opacity-40"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </span>
            ))}

            <input
              ref={inputRef}
              id={inputId}
              type="text"
              value={query}
              disabled={isInputDisabled}
              onChange={(e) => handleInputChange(e.target.value)}
              onKeyDown={handleKeyDown}
              onFocus={() => {
                if (query.trim().length > 0) setIsOpen(true);
              }}
              onBlur={() => {
                setIsOpen(false);
                setActiveIndex(-1);
              }}
              placeholder={
                atLimit
                  ? "Maximum of 6 medicines reached"
                  : medicines.length === 0
                    ? "Type a medicine, e.g. Dolo, Crocin, Warfarin"
                    : "Add another medicine…"
              }
              autoComplete="off"
              autoCorrect="off"
              spellCheck={false}
              role="combobox"
              aria-expanded={showDropdown}
              aria-controls={listboxId}
              aria-autocomplete="list"
              aria-activedescendant={
                showDropdown && effectiveActiveIndex >= 0
                  ? `${listboxId}-option-${effectiveActiveIndex}`
                  : undefined
              }
              className="min-w-[180px] flex-1 bg-transparent px-2 py-1.5 text-[16px] text-ink placeholder:text-muted focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
            />
          </div>
        </div>

        {showDropdown && (
          <ul
            id={listboxId}
            role="listbox"
            aria-label="Medicine suggestions"
            className="absolute left-0 right-0 z-20 mt-1.5 max-h-60 overflow-y-auto rounded-[10px] border border-hairline bg-surface py-1"
          >
            {filteredSuggestions.map((suggestion, index) => {
              const isActive = index === effectiveActiveIndex;
              return (
                <li
                  key={suggestion}
                  id={`${listboxId}-option-${index}`}
                  role="option"
                  aria-selected={isActive}
                >
                  <button
                    type="button"
                    onMouseDown={(e) => {
                      e.preventDefault();
                      addMedicine(suggestion);
                    }}
                    className={clsx(
                      "flex min-h-[44px] w-full items-center px-3.5 py-2 text-left text-[15px] transition-colors duration-150",
                      isActive
                        ? "bg-accent-tint font-medium text-ink"
                        : "text-ink hover:bg-accent-tint"
                    )}
                  >
                    {suggestion}
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <p className="mt-2 text-[13px] text-muted">
        {atLimit
          ? "Maximum of 6 medicines reached for the demo"
          : "Press Enter to add · up to 6"}
      </p>
    </div>
  );
}
