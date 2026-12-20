import { createContext, type ReactNode, useContext, useEffect, useState } from "react";

const ToastContext = createContext<(message: string) => void>(() => {});

export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState("");

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(""), 5000);
    return () => clearTimeout(timer);
  }, [toast]);

  return (
    <ToastContext.Provider value={setToast}>
      {children}
      {toast && (
        <div
          role="alert"
          className="animate-up fixed bottom-5 left-1/2 z-50 w-max max-w-[90vw] -translate-x-1/2 rounded-xl border border-line-hi bg-solid px-4 py-2.5 text-[13px] shadow-glow"
        >
          {toast}
        </div>
      )}
    </ToastContext.Provider>
  );
}
