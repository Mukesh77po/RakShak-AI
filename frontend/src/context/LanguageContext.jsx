import { createContext, useContext, useMemo, useState } from "react";
import { messages } from "../i18n.js";

const LanguageContext = createContext(null);

export function LanguageProvider({ children }) {
  const [lang, setLang] = useState(() => localStorage.getItem("rakshak-lang") || "en");
  const selectLanguage = (nextLang) => {
    localStorage.setItem("rakshak-lang", nextLang);
    setLang(nextLang);
  };
  const value = useMemo(() => ({ lang, setLang: selectLanguage, t: messages[lang] || messages.en }), [lang]);
  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLanguage() {
  return useContext(LanguageContext);
}
