import { Toast } from "radix-ui";
import { useLayoutEffect, useRef, type ReactNode } from "react";
import { Icone } from "@/components/Icone";

export function Notifications({ children }: { children: ReactNode }) {
  const notifications = useRef<HTMLOListElement>(null);

  useLayoutEffect(() => {
    const zone = notifications.current;
    if (!zone || typeof ResizeObserver === "undefined") return;
    const racine = document.documentElement;
    const observateur = new ResizeObserver(() => {
      const cadre = zone.getBoundingClientRect();
      if (!cadre.height) {
        racine.style.removeProperty("--hauteur-notifications");
        return;
      }
      racine.style.setProperty(
        "--hauteur-notifications",
        `${cadre.height + 8}px`,
      );
      const actif = document.activeElement;
      if (
        !(actif instanceof HTMLElement) ||
        actif === document.body ||
        zone.contains(actif)
      )
        return;
      const cible = actif.getBoundingClientRect();
      if (
        cible.left < cadre.right &&
        cible.right > cadre.left &&
        cible.bottom > cadre.top
      ) {
        actif.scrollIntoView?.({ block: "nearest", inline: "nearest" });
      }
    });
    observateur.observe(zone);
    return () => {
      observateur.disconnect();
      racine.style.removeProperty("--hauteur-notifications");
    };
  }, []);

  return (
    <Toast.Provider duration={7000} label="Notification">
      {children}
      <Toast.Viewport
        ref={notifications}
        label="Notifications ({hotkey})"
        className="pas-a-l-impression pointer-events-none fixed right-0 bottom-[calc(var(--hauteur-barre,0px)+1rem)] z-50 flex w-full max-w-sm flex-col gap-2 px-3 lg:right-5 lg:px-0"
      />
    </Toast.Provider>
  );
}

export function NotificationSucces({
  titre,
  children,
}: {
  titre: string;
  children?: ReactNode;
}) {
  return (
    <Toast.Root
      type="background"
      role="status"
      aria-live="off"
      className="notification-succes pointer-events-auto grid grid-cols-[minmax(0,1fr)_auto] items-start gap-2 rounded-xl border border-l-4 border-l-succes bg-card py-2 pr-2 pl-3 text-foreground shadow-lg"
    >
      <div className="min-w-0 self-center py-1 wrap-anywhere">
        <Toast.Title className="leading-snug font-bold text-succes">
          {titre}
        </Toast.Title>
        {children && (
          <Toast.Description className="mt-1 text-sm text-muted-foreground">
            {children}
          </Toast.Description>
        )}
      </div>
      <Toast.Close
        aria-label="Fermer la notification"
        className="inline-grid size-11 place-items-center rounded-md hover:bg-accent"
      >
        <Icone nom="fermer" className="size-5" />
      </Toast.Close>
    </Toast.Root>
  );
}
