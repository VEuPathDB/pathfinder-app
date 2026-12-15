"use client";

import { createContext, use, type ReactNode } from "react";

export interface SharedAccess {
  token: string;
  password: string | null;
}

const SharedAccessContext = createContext<SharedAccess | null>(null);

export function SharedAccessProvider({
  value,
  children,
}: {
  value: SharedAccess | null;
  children: ReactNode;
}) {
  return (
    <SharedAccessContext.Provider value={value}>
      {children}
    </SharedAccessContext.Provider>
  );
}

export function useSharedAccess(): SharedAccess | null {
  return use(SharedAccessContext);
}
