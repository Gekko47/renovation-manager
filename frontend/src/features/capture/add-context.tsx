"use client";

import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

/** A photo on the server that gets its place now. */
export interface PhotoToPlace {
  assetId: string;
  /** An alternative that was saved before anyone chose its item. */
  draftId?: string | null;
  draftName?: string;
}

/** What is known already when the Add sheet opens. */
export interface AddStart {
  roomId?: string;
  itemId?: string;
  supplierId?: string;
  /** The alternative is added to this visit; the visit also fixes the store. */
  visitId?: string;
  photo?: PhotoToPlace;
}

interface AddContextValue {
  /** Opens the one Add sheet. Without a start it uses what the page shows. */
  openAdd: (start?: AddStart) => void;
  setPageStart: (start: AddStart) => void;
}

const AddContext = createContext<AddContextValue>({
  openAdd: () => {},
  setPageStart: () => {},
});

export function useAdd() {
  return useContext(AddContext).openAdd;
}

/** Tells the Add button which room, item or visit the page is about. */
export function useAddStart({ roomId, itemId, supplierId, visitId }: AddStart) {
  const { setPageStart } = useContext(AddContext);
  useEffect(() => {
    setPageStart({ roomId, itemId, supplierId, visitId });
    return () => setPageStart({});
  }, [itemId, roomId, setPageStart, supplierId, visitId]);
}

export function AddProvider({
  sheet,
  children,
}: {
  /** Draws the sheet; passed in, so that pages do not import the whole form. */
  sheet: (props: { start: AddStart | null; onClose: () => void }) => ReactNode;
  children: ReactNode;
}) {
  const [pageStart, setPageStart] = useState<AddStart>({});
  const [start, setStart] = useState<AddStart | null>(null);
  const value = useMemo(
    () => ({
      openAdd: (next?: AddStart) => setStart(next ?? pageStart),
      setPageStart,
    }),
    [pageStart],
  );
  return (
    <AddContext.Provider value={value}>
      {children}
      {sheet({ start, onClose: () => setStart(null) })}
    </AddContext.Provider>
  );
}
