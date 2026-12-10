/*
 * Plans éprouvés (direction Vercel, 2026-11-13) : les chargements qui ont déjà réussi sur cette machine, rejoués
 * en un clic tels quels. Le modèle chargé porte un liseré vert et sa pastille vivante ; les autres se chargent.
 *
 * Rien ne s'affiche si le serveur ne connaît aucun plan (ou ne sait pas encore les lister) : pas de section vide.
 */

import { useCallback, useEffect, useState, type ReactElement } from 'react';
import { Button, cn } from '../../shared/design';
import { dechargerModele, lireEtatInference, type StatutInference } from '../../shared/api';
import { degradeProjet } from '../../chat/conversation/groupes-conversations';
import { envoyer, journal, obtenir } from '../api/client';
import { entier } from '../format';

interface PlanEprouve {
  readonly identifiant: string;
  readonly plan: {
    readonly moteur: string;
    readonly couches_gpu: number;
    readonly contexte: number;
    readonly type_kv_cache: string | null;
  };
}

/** `depot::fichier.Q4_K_M.gguf` → `fichier`, et la quantification à part. */
function lire(identifiant: string): { nom: string; quant: string | null } {
  const fichier = (identifiant.split('::').pop() ?? identifiant).split('/').pop() ?? identifiant;
  const sans = fichier.replace(/\.gguf$/i, '');
  const quant = /[.-]((?:i1-)?(?:UD-)?(?:IQ|Q)\d[\w]*|W\d[\w-]*|BF16|F16)$/i.exec(sans)?.[1] ?? null;
  return { nom: quant === null ? sans : sans.slice(0, -quant.length - 1), quant };
}

function usePlans(): { plans: readonly PlanEprouve[]; statut: StatutInference | null; relire: () => void } {
  const [plans, setPlans] = useState<readonly PlanEprouve[]>([]);
  const [statut, setStatut] = useState<StatutInference | null>(null);
  const relire = useCallback((): void => {
    obtenir<PlanEprouve[]>('/inference/plans-eprouves').then(setPlans)
      .catch((cause: unknown) => journal.erreur('plans éprouvés non servis', cause));
    lireEtatInference().then(setStatut).catch((cause: unknown) => journal.erreur('état du moteur', cause));
  }, []);
  useEffect((): void => {
    relire();
  }, [relire]);
  return { plans, statut, relire };
}

function Puce({ children }: { children: string }): ReactElement {
  return <span className="rounded-md border border-border px-2 py-0.5 font-mono text-xs text-text-2">{children}</span>;
}

function EnTetePlan({ nom, moteur, charge, enCours }: {
  nom: string;
  moteur: string;
  charge: boolean;
  enCours: boolean;
}): ReactElement {
  return (
    <div className="flex items-center gap-3">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-sm font-semibold text-white"
        style={{ background: degradeProjet(nom) }}>{nom.charAt(0).toUpperCase()}</span>
      <span className="min-w-0 flex-1">
        <span className="block truncate font-medium text-text">{nom}</span>
        <span className="block truncate font-mono text-xs text-text-3">{moteur}</span>
      </span>
      {(charge || enCours) && (
        <span className={cn('flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs',
          charge ? 'bg-ok-soft text-ok' : 'bg-accent-soft text-accent')}>
          <span className="eh-pouls h-1.5 w-1.5 rounded-full bg-current" />{charge ? 'Chargé' : 'Chargement…'}
        </span>
      )}
    </div>
  );
}

function CartePlan({ plan, statut, onAction }: {
  plan: PlanEprouve;
  statut: StatutInference | null;
  onAction: (action: () => Promise<unknown>) => void;
}): ReactElement {
  const { nom, quant } = lire(plan.identifiant);
  const charge = statut?.modele === plan.identifiant && statut.etat === 'pret';
  const enCours = statut?.modele === plan.identifiant && statut.etat === 'en_cours';
  const charger = (): Promise<unknown> => envoyer(`/inference/plans-eprouves/${encodeURI(plan.identifiant)}/charger`, {});
  return (
    <article className={cn('eh-souleve relative flex flex-col gap-4 overflow-hidden rounded-xl border bg-bg p-5',
      charge ? 'border-border-strong' : 'border-border')}>
      {charge && <span className="absolute inset-x-0 top-0 h-0.5 bg-ok" />}
      <EnTetePlan nom={nom} moteur={plan.plan.moteur} charge={charge} enCours={enCours} />
      <div className="flex flex-wrap gap-1.5">
        {quant !== null && <Puce>{quant}</Puce>}
        <Puce>{`${entier(Math.round(plan.plan.contexte / 1024))}K contexte`}</Puce>
        <Puce>{plan.plan.couches_gpu < 0 ? 'tout sur la carte' : `${plan.plan.couches_gpu} couches carte`}</Puce>
        {plan.plan.type_kv_cache !== null && <Puce>{`KV ${plan.plan.type_kv_cache}`}</Puce>}
      </div>
      {charge ? (
        <Button variant="secondary" onClick={(): void => onAction(() => dechargerModele())}>Décharger</Button>
      ) : (
        <Button variant="primary" disabled={enCours} onClick={(): void => onAction(charger)}>
          {enCours ? 'Chargement…' : 'Charger'}
        </Button>
      )}
    </article>
  );
}

export function PlansEprouves(): ReactElement | null {
  const { plans, statut, relire } = usePlans();
  const [erreur, setErreur] = useState<string | null>(null);
  const agir = (action: () => Promise<unknown>): void => {
    setErreur(null);
    action().then(relire).catch((cause: unknown) => {
      journal.erreur('action sur un plan éprouvé', cause);
      setErreur(cause instanceof Error ? cause.message : 'Action refusée.');
    });
  };
  if (plans.length === 0) {
    return null;
  }
  return (
    <section className="eh-entre mb-9 space-y-3">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-md font-semibold tracking-tight text-text">Plans éprouvés</h2>
        <span className="text-sm text-text-3">Rejoués tels qu'ils ont marché</span>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {plans.map((plan) => <CartePlan key={plan.identifiant} plan={plan} statut={statut} onAction={agir} />)}
      </div>
      {erreur !== null && <p className="text-xs text-critical">{erreur}</p>}
    </section>
  );
}
