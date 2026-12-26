import { createContext, useContext } from 'react';

export const AppCtx = createContext({
  lang: 'de',
  countries: [],
  countryIds: new Set(),
  online: true,
});

export function useApp() {
  return useContext(AppCtx);
}
