import { useMemo, useState, type FormEvent, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useGenerateTrip, useHealthCheck, useRegenerateTrip } from '@workspace/api-client-react';
import type { TripInput, TripPlan, TripVariationInput } from '@workspace/api-client-react';
import { AlertCircle, ArrowDownRight, ArrowRight, ArrowUpRight, Check, Clock3, Compass, LoaderCircle, MapPin, RefreshCw, Utensils, Wallet, BusFront } from 'lucide-react';
import { ErrorBoundary } from '@/components/error-boundary';
import { Toaster } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import NotFound from '@/pages/not-found';
import { Route, Switch, useLocation, Router as WouterRouter } from 'wouter';

const queryClient = new QueryClient();
type Currency = TripInput['currency'];

const currencySymbol: Record<Currency, string> = { EUR: '€', USD: '$', UAH: '₴' };
function formatMoney(value: number, currency: Currency) {
  return `${currencySymbol[currency]}${new Intl.NumberFormat('uk-UA', { maximumFractionDigits: 0 }).format(value)}`;
}

function estimateDayTotal(day: TripPlan['days'][number]) {
  const activityCost = [day.morning, day.afternoon, day.evening]
    .flat()
    .reduce((total, activity) => total + activity.estimatedCost, 0);

  return day.accommodationEstimate + day.mealsEstimate + day.transportEstimate + day.otherEstimate + activityCost;
}

function errorMessage(error: unknown) {
  if (error instanceof Error && error.message) return error.message.replace(/^Error:\s*/, '');
  return 'Сервер не зміг створити маршрут. Спробуйте ще раз трохи пізніше.';
}

function LoadingPlan() {
  return (
    <section className="soft-card rounded-[28px] p-6 md:p-9" aria-label="Створюємо маршрут" data-testid="loading-itinerary">
      <div className="flex items-center gap-3">
        <span className="grid h-11 w-11 place-items-center rounded-full bg-[#f3e0d8] text-[#8e5948]"><LoaderCircle className="h-5 w-5 animate-spin" /></span>
        <div><p className="font-semibold">Прокладаємо маршрут</p><p className="text-sm text-[#86756a]">Збираємо дні, місця й орієнтовні витрати</p></div>
      </div>
      <div className="mt-8 space-y-5">
        {[0, 1, 2].map((item) => <div key={item} className="animate-pulse border-t border-[#e9ded0] pt-5" data-testid={`skeleton-day-${item + 1}`}>
          <div className="h-4 w-32 rounded bg-[#e9dfd2]" />
          <div className="mt-4 grid gap-3 sm:grid-cols-3"><div className="h-24 rounded-2xl bg-[#f0e9df]" /><div className="h-24 rounded-2xl bg-[#f0e9df]" /><div className="h-24 rounded-2xl bg-[#f0e9df]" /></div>
        </div>)}
      </div>
    </section>
  );
}

function ActivityGroup({ title, activities, index, tint, currency }: { title: string; activities: TripPlan['days'][number]['morning']; index: number; tint: string; currency: Currency }) {
  return (
    <div className={`rounded-2xl border border-[#e7ddd0] p-4 ${tint}`} data-testid={`activity-group-${index}`}>
      <div className="mb-3 flex items-center justify-between gap-2">
        <span className="text-[11px] font-bold uppercase tracking-[.16em] text-[#806a5a]">{title}</span>
        <Clock3 className="h-4 w-4 text-[#a48b79]" aria-hidden="true" />
      </div>
      {activities.length === 0 ? <p className="text-sm text-[#8d7c6f]">Час для вільного ритму</p> : <div className="space-y-3">
        {activities.map((activity, activityIndex) => <article key={`${activity.name}-${activityIndex}`} className="border-t border-[#d9ccbc]/70 pt-3 first:border-0 first:pt-0" data-testid={`activity-${index}-${activityIndex}`}>
          <div className="flex items-start justify-between gap-3">
            <h4 className="text-sm font-semibold leading-snug text-[#40332a]" data-testid={`text-activity-name-${index}-${activityIndex}`}>{activity.name}</h4>
            <span className="shrink-0 text-xs font-semibold text-[#76513e]" data-testid={`text-activity-cost-${index}-${activityIndex}`}>{formatMoney(activity.estimatedCost, currency)}</span>
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-[#7d7064]" data-testid={`text-activity-description-${index}-${activityIndex}`}>{activity.description}</p>
          <p className="mt-2 text-[11px] text-[#9a8675]" data-testid={`text-activity-time-${index}-${activityIndex}`}>{activity.timeEstimate}</p>
        </article>)}
      </div>}
    </div>
  );
}

function Itinerary({ plan, onAlternative, onEconomy, isWorking, currency }: {
  plan: TripPlan;
  onAlternative: () => void;
  onEconomy: () => void;
  isWorking: boolean;
  currency: Currency;
}) {
  const breakdown = plan.budget.breakdown || [];
  const maxBar = Math.max(...breakdown.map((category) => category.amount), 1);
  return (
    <div className="space-y-6" data-testid="itinerary-result">
      <section className="relative overflow-hidden rounded-[30px] bg-[#593f31] px-6 py-8 text-[#fff8ec] md:px-9 md:py-10">
        <div className="absolute -right-16 -top-24 h-64 w-64 rounded-full border border-white/10" />
        <div className="absolute -right-4 -top-12 h-44 w-44 rounded-full border border-white/10" />
        <div className="relative max-w-3xl">
          <div className="flex flex-wrap items-center gap-2 text-xs font-semibold uppercase tracking-[.17em] text-[#e8cfc0]"><MapPin className="h-3.5 w-3.5" />Ваш маршрут</div>
          <h2 className="display-font mt-4 text-4xl leading-tight md:text-5xl" data-testid="text-plan-destination">{plan.destination}</h2>
          <p className="mt-4 max-w-2xl text-sm leading-7 text-[#f1dfd1] md:text-base" data-testid="text-plan-summary">{plan.summary}</p>
          <div className="mt-7 flex flex-wrap gap-3">
            <button type="button" onClick={onAlternative} disabled={isWorking} className="inline-flex min-h-11 items-center gap-2 rounded-full bg-[#f3dfd3] px-5 text-sm font-semibold text-[#50372a] transition hover:bg-white disabled:cursor-wait disabled:opacity-60" data-testid="button-alternative-route">
              <RefreshCw className={`h-4 w-4 ${isWorking ? 'animate-spin' : ''}`} /> Інший маршрут
            </button>
            {plan.budget.withinBudget === false && <button type="button" onClick={onEconomy} disabled={isWorking} className="inline-flex min-h-11 items-center gap-2 rounded-full border border-[#ead1bd]/40 px-5 text-sm font-semibold text-[#fff8ec] transition hover:bg-white/10 disabled:opacity-60" data-testid="button-economy-route">
              <ArrowDownRight className="h-4 w-4" /> Зробити ощадніше
            </button>}
          </div>
        </div>
        <div className="relative mt-8 grid grid-cols-2 gap-3 sm:max-w-xl">
          <div className="rounded-2xl bg-white/10 p-4"><p className="text-xs text-[#e9d5c7]">План витрат</p><p className="mt-1 text-xl font-semibold" data-testid="text-budget-total">{formatMoney(plan.budget.totalBudget, plan.budget.currency)}</p></div>
          <div className="rounded-2xl bg-white/10 p-4"><p className="text-xs text-[#e9d5c7]">Орієнтовно всього</p><p className="mt-1 text-xl font-semibold" data-testid="text-estimated-total">{formatMoney(plan.budget.estimatedTotal, plan.budget.currency)}</p></div>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="space-y-5">
          {plan.days.map((day) => <section className="soft-card rounded-[26px] p-5 md:p-7" key={day.dayNumber} data-testid={`card-trip-day-${day.dayNumber}`}>
            <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
              <div><p className="text-[11px] font-bold uppercase tracking-[.18em] text-[#ad7968]">День {day.dayNumber}</p><h3 className="display-font mt-1 text-2xl text-[#49372c]" data-testid={`text-day-title-${day.dayNumber}`}>{day.title}</h3></div>
              <span className="rounded-full bg-[#f2e7d9] px-3 py-1.5 text-xs font-semibold text-[#755843]" data-testid={`text-day-cost-${day.dayNumber}`}>{formatMoney(estimateDayTotal(day), currency)} / день</span>
            </div>
            <div className="grid gap-3 md:grid-cols-3">
              <ActivityGroup title="Ранок" activities={day.morning} index={day.dayNumber * 10 + 1} tint="bg-[#fcf4e8]" currency={currency} />
              <ActivityGroup title="Після обіду" activities={day.afternoon} index={day.dayNumber * 10 + 2} tint="bg-[#f8eeeb]" currency={currency} />
              <ActivityGroup title="Вечір" activities={day.evening} index={day.dayNumber * 10 + 3} tint="bg-[#f4eee5]" currency={currency} />
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <div className="flex gap-3 rounded-2xl bg-[#f4eee5] p-4" data-testid={`tip-food-${day.dayNumber}`}><Utensils className="mt-0.5 h-4 w-4 shrink-0 text-[#ad7968]" /><div><p className="text-xs font-bold text-[#59483b]">Їжа</p><p className="mt-1 text-xs leading-relaxed text-[#796b60]">{day.foodTip}</p></div></div>
              <div className="flex gap-3 rounded-2xl bg-[#f4eee5] p-4" data-testid={`tip-transport-${day.dayNumber}`}><BusFront className="mt-0.5 h-4 w-4 shrink-0 text-[#ad7968]" /><div><p className="text-xs font-bold text-[#59483b]">Пересування</p><p className="mt-1 text-xs leading-relaxed text-[#796b60]">{day.transportTip}</p></div></div>
            </div>
          </section>)}
        </div>

        <aside className="space-y-5 lg:sticky lg:top-6 lg:self-start">
          <section className="soft-card rounded-[26px] p-5 md:p-6" data-testid="budget-breakdown">
            <div className="flex items-center gap-2"><Wallet className="h-4 w-4 text-[#a36e5d]" /><h3 className="font-semibold">Куди підуть кошти</h3></div>
            <div className="mt-5 space-y-4">
              {breakdown.map((category) => <div key={category.key} data-testid={`budget-category-${category.key}`}>
                <div className="mb-2 flex items-center justify-between gap-2 text-xs"><span className="text-[#75665a]">{category.label}</span><span className="font-semibold text-[#49372c]">{formatMoney(category.amount, plan.budget.currency)} <span className="font-normal text-[#9a8879]">· {category.sharePercent}%</span></span></div>
                <div className="h-1.5 overflow-hidden rounded-full bg-[#ede4d9]"><div className="budget-bar h-full rounded-full bg-[#bc8977]" style={{ transform: `scaleX(${category.amount / maxBar})` }} /></div>
              </div>)}
            </div>
            <div className={`mt-6 rounded-2xl p-4 ${plan.budget.withinBudget ? 'bg-[#edf0e5]' : 'bg-[#f9e7e1]'}`} data-testid="status-budget-warning">
              <div className="flex items-start gap-2.5">
                {plan.budget.withinBudget ? <Check className="mt-0.5 h-4 w-4 text-[#68734e]" /> : <AlertCircle className="mt-0.5 h-4 w-4 text-[#a94e3d]" />}
                <div><p className={`text-sm font-semibold ${plan.budget.withinBudget ? 'text-[#56613d]' : 'text-[#964938]'}`}>{plan.budget.withinBudget ? 'У межах бюджету' : 'Маршрут перевищує бюджет'}</p>
                  <p className="mt-1 text-xs leading-relaxed text-[#766a60]">{plan.budget.withinBudget ? `Залишається ${formatMoney(plan.budget.remaining, plan.budget.currency)} на непередбачені витрати.` : `Не вистачає ${formatMoney(Math.abs(plan.budget.remaining), plan.budget.currency)}. Спробуйте ощадніший маршрут.`}</p>
                </div>
              </div>
            </div>
            <div className="mt-4 flex justify-between border-t border-[#e9ded0] pt-4 text-sm"><span className="text-[#766a60]">У середньому на день</span><strong data-testid="text-per-day">{formatMoney(plan.budget.perDay, plan.budget.currency)}</strong></div>
          </section>
          <p className="px-2 text-xs leading-relaxed text-[#8e7e70]" data-testid="text-disclaimer">{plan.disclaimer}</p>
        </aside>
      </div>
    </div>
  );
}

function Home() {
  const [destination, setDestination] = useState('');
  const [budget, setBudget] = useState('');
  const [currency, setCurrency] = useState<Currency>('UAH');
  const [days, setDays] = useState('3');
  const [formError, setFormError] = useState('');
  const [plan, setPlan] = useState<TripPlan | null>(null);
  const [lastRequest, setLastRequest] = useState<TripInput | null>(null);
  const health = useHealthCheck();
  const generate = useGenerateTrip();
  const regenerate = useRegenerateTrip();
  const isWorking = generate.isPending || regenerate.isPending;
  const apiError = generate.error || regenerate.error;
  const request = useMemo<TripInput | null>(() => {
    const amount = Number(budget);
    if (!destination.trim() || amount <= 0 || !Number.isFinite(amount)) return null;
    return { destination: destination.trim(), budget: amount, currency, days: Number(days) };
  }, [destination, budget, currency, days]);

  function submitTrip(input: TripInput) {
    setLastRequest(input);
    generate.mutate({ data: input }, { onSuccess: (result) => setPlan(result) });
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError('');

    const destinationValue = destination.trim();
    const budgetValue = Number(budget);
    const daysValue = Number(days);

    if (!destinationValue || destinationValue.length < 2) {
      setFormError('Введіть назву міста або країни (мінімум 2 символи).');
      return;
    }

    if (destinationValue.length > 100) {
      setFormError('Назва напрямку не повинна перевищувати 100 символів.');
      return;
    }

    if (!budget.trim() || !Number.isFinite(budgetValue) || budgetValue <= 0) {
      setFormError('Введіть коректний бюджет — число більше нуля.');
      return;
    }

    if (budgetValue > 10000000) {
      setFormError('Бюджет не повинен перевищувати 10 000 000.');
      return;
    }

    if (!Number.isInteger(daysValue) || daysValue < 1 || daysValue > 14) {
      setFormError('Кількість днів має бути цілим числом від 1 до 14.');
      return;
    }

    submitTrip({
      destination: destinationValue,
      budget: budgetValue,
      currency,
      days: daysValue,
    });
  }

  function createVariation(economyMode: boolean) {
    const originalRequest = lastRequest;
    if (!plan || !originalRequest) return;
    const previousActivityNames = plan.days.flatMap((day) => [...day.morning, ...day.afternoon, ...day.evening].map((activity) => activity.name)).slice(0, 100);
    const data: TripVariationInput = { ...originalRequest, previousActivityNames, economyMode };
    regenerate.mutate({ data }, { onSuccess: (result) => setPlan(result) });
  }

  return (
    <main className="trip-shell grain">
      <div className="mx-auto max-w-[1240px] px-4 pb-16 pt-5 sm:px-7 md:pt-8">
        <header className="mb-7 flex items-center justify-between">
          <div className="flex items-center gap-3" data-testid="brand-tripai">
            <span className="grid h-10 w-10 place-items-center rounded-[14px] bg-[#654938] text-[#fff4e7]"><Compass className="h-5 w-5" /></span>
            <div><p className="text-sm font-bold tracking-tight text-[#4e3b2e]">TripAI <span className="font-normal text-[#a17b68]">mini</span></p><p className="text-[10px] uppercase tracking-[.17em] text-[#9c8877]">Подорожуйте зі змістом</p></div>
          </div>
          <div className="hidden items-center gap-2 rounded-full border border-[#dfd2c2] bg-[#fbf7ef]/80 px-3 py-2 text-xs text-[#7c6a5b] sm:flex" data-testid="status-api">
            <span className={`h-2 w-2 rounded-full ${health.isError ? 'bg-[#b65e4b]' : health.isLoading ? 'bg-[#c6a578]' : 'bg-[#83906b]'}`} />
            {health.isError ? 'Сервер недоступний' : health.isLoading ? 'Перевіряємо зв’язок' : 'На зв’язку'}
          </div>
        </header>

        <section className="mb-8 grid items-end gap-7 md:grid-cols-[1fr_auto] md:gap-10">
          <div className="page-enter">
            <p className="mb-3 flex items-center gap-2 text-xs font-bold uppercase tracking-[.2em] text-[#a87765]"><span className="h-px w-7 bg-[#c99c88]" />Місто за містом</p>
            <h1 className="display-font max-w-3xl text-[2.65rem] leading-[1.08] tracking-[-.035em] text-[#49362a] sm:text-5xl md:text-[3.8rem]">День, який <em className="font-medium text-[#ad7968]">ваш.</em><br className="hidden sm:block" /> Маршрут — продуманий.</h1>
            <p className="mt-4 max-w-xl text-sm leading-6 text-[#79695d] md:text-base">Знайдіть свій ритм у новому місті — з ідеями на кожен день і витратами, які не стануть сюрпризом.</p>
          </div>
          <div className="hidden items-center gap-2 pb-2 text-xs text-[#9b8878] md:flex"><span className="h-px w-10 bg-[#d6c3b1]" />Особистий план подорожі<ArrowRight className="h-3.5 w-3.5" /></div>
        </section>

        <div className="grid items-start gap-6 lg:grid-cols-[340px_minmax(0,1fr)] lg:gap-8">
          <section className="soft-card page-enter stagger-1 rounded-[27px] p-5 md:p-6">
            <div className="mb-5"><p className="text-[11px] font-bold uppercase tracking-[.17em] text-[#aa7867]">Ваші побажання</p><h2 className="display-font mt-1 text-2xl text-[#4b382c]">З чого почнемо?</h2></div>
            <form noValidate onSubmit={handleSubmit} className="space-y-4" data-testid="form-trip-request">
              <label className="block text-xs font-semibold text-[#68584b]" htmlFor="destination">Куди вирушаємо?</label>
              <div className="-mt-2 flex items-center rounded-xl border border-[#dfd4c7] bg-[#fffdf8] px-3">
                <MapPin className="h-4 w-4 text-[#b17e6e]" /><input id="destination" value={destination} onChange={(event) => setDestination(event.target.value)} placeholder="Наприклад, Львів" minLength={2} maxLength={100} required className="field-focus h-12 w-full border-0 bg-transparent px-3 text-sm outline-none placeholder:text-[#b3a495]" data-testid="input-destination" />
              </div>
              <div className="grid grid-cols-[1fr_112px] gap-3">
                <label className="text-xs font-semibold text-[#68584b]" htmlFor="budget">Бюджет загалом
                  <div className="mt-2 flex items-center rounded-xl border border-[#dfd4c7] bg-[#fffdf8] px-3"><Wallet className="h-4 w-4 text-[#b17e6e]" /><input id="budget" type="number" value={budget} onChange={(event) => setBudget(event.target.value)} placeholder="25000" min="1" max="10000000" step="any" required className="field-focus h-12 w-full border-0 bg-transparent px-3 text-sm outline-none placeholder:text-[#b3a495]" data-testid="input-budget" /></div>
                </label>
                <label className="text-xs font-semibold text-[#68584b]" htmlFor="currency">Валюта
                  <select id="currency" value={currency} onChange={(event) => setCurrency(event.target.value as Currency)} className="field-focus mt-2 h-12 w-full rounded-xl border border-[#dfd4c7] bg-[#fffdf8] px-3 text-sm outline-none" data-testid="select-currency">
                    {(['UAH', 'EUR', 'USD'] as Currency[]).map((value) => <option key={value} value={value}>{value}</option>)}
                  </select>
                </label>
              </div>
              <label className="block text-xs font-semibold text-[#68584b]" htmlFor="days">Скільки днів?</label>
              <div className="-mt-2 flex items-center rounded-xl border border-[#dfd4c7] bg-[#fffdf8] px-3"><Clock3 className="h-4 w-4 text-[#b17e6e]" /><input id="days" type="number" value={days} onChange={(event) => setDays(event.target.value)} min="1" max="14" step="1" required className="field-focus h-12 w-full border-0 bg-transparent px-3 text-sm outline-none" data-testid="input-days" /><span className="text-xs text-[#998675]">днів</span></div>
              {formError && <p className="flex items-start gap-2 text-xs leading-relaxed text-[#a94e3d]" role="alert" data-testid="text-form-error"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />{formError}</p>}
              <button type="submit" disabled={isWorking} className="group mt-1 flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-[#654938] px-4 text-sm font-semibold text-[#fff8ed] shadow-[0_8px_18px_rgba(76,51,35,.15)] transition hover:-translate-y-0.5 hover:bg-[#765441] disabled:cursor-wait disabled:opacity-60" data-testid="button-generate-trip">
                {isWorking ? <><LoaderCircle className="h-4 w-4 animate-spin" /> Складаємо маршрут…</> : <>Спланувати подорож <ArrowUpRight className="h-4 w-4 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" /></>}
              </button>
              <p className="text-center text-[11px] leading-relaxed text-[#9a8878]" data-testid="text-budget-note">Розрахунок приблизний і допоможе зорієнтуватися до поїздки.</p>
            </form>
          </section>

          <section className="page-enter stagger-2 min-w-0">
            {isWorking ? <LoadingPlan /> : apiError ? <div className="soft-card rounded-[28px] p-7 md:p-10" role="alert" data-testid="status-api-error">
              <span className="grid h-12 w-12 place-items-center rounded-full bg-[#f8e6e0] text-[#a94e3d]"><AlertCircle className="h-5 w-5" /></span>
              <h2 className="display-font mt-5 text-2xl text-[#49372c]">Не вдалося створити маршрут</h2>
              <p className="mt-2 max-w-lg text-sm leading-6 text-[#79695d]" data-testid="text-api-error">{errorMessage(apiError)}</p>
              <button type="button" onClick={() => lastRequest && submitTrip(lastRequest)} disabled={!lastRequest || isWorking} className="mt-5 inline-flex min-h-11 items-center gap-2 rounded-full bg-[#654938] px-5 text-sm font-semibold text-[#fff8ed] disabled:opacity-50" data-testid="button-retry-generation"><RefreshCw className="h-4 w-4" />Спробувати ще раз</button>
              </div> : plan ? <Itinerary plan={plan} currency={plan.budget.currency} isWorking={isWorking} onAlternative={() => createVariation(false)} onEconomy={() => createVariation(true)} /> :
              <div className="soft-card flex min-h-[390px] flex-col items-center justify-center overflow-hidden rounded-[28px] px-6 py-10 text-center" data-testid="empty-itinerary">
                <div className="relative mb-6 grid h-28 w-28 place-items-center">
                  <span className="absolute inset-0 rounded-full border border-[#dfcbbc]" /><span className="absolute inset-3 rounded-full border border-[#e7d9ca]" /><span className="absolute inset-6 rounded-full bg-[#f4e8db]" />
                  <Compass className="relative h-8 w-8 text-[#9c705e]" />
                  <span className="absolute right-3 top-2 h-2 w-2 rounded-full bg-[#cd9d88]" /><span className="absolute bottom-2 left-2 h-1.5 w-1.5 rounded-full bg-[#bca987]" />
                </div>
                <p className="text-[11px] font-bold uppercase tracking-[.2em] text-[#ae7e6d]">Карта ще порожня</p>
                <h2 className="display-font mt-2 max-w-md text-3xl leading-tight text-[#4d392d]">Ваші наступні враження починаються тут.</h2>
                <p className="mt-3 max-w-sm text-sm leading-6 text-[#817164]" data-testid="text-empty-state">Додайте місто, бюджет і кількість днів — ми підготуємо маршрут саме для цієї подорожі.</p>
              </div>}
          </section>
        </div>
        <footer className="mt-12 flex flex-col gap-2 border-t border-[#dfd3c4] pt-5 text-[11px] text-[#9a8878] sm:flex-row sm:items-center sm:justify-between" data-testid="footer-tripai">
          <span>TripAI mini · Плануйте з цікавістю, подорожуйте у своєму темпі.</span>
          <span>{health.isError ? 'Зв’язок із сервісом відсутній' : 'Орієнтовні ціни можуть змінюватися.'}</span>
        </footer>
      </div>
    </main>
  );
}

function Router() {
  return <Switch><Route path="/" component={Home} /><Route component={NotFound} /></Switch>;
}

function RoutedErrorBoundary({ children }: { children: ReactNode }) {
  const [location] = useLocation();
  return <ErrorBoundary resetKey={location}>{children}</ErrorBoundary>;
}

function App() {
  return <QueryClientProvider client={queryClient}><TooltipProvider><WouterRouter base={import.meta.env.BASE_URL.replace(/\/$/, '')}><RoutedErrorBoundary><Router /></RoutedErrorBoundary></WouterRouter><Toaster /></TooltipProvider></QueryClientProvider>;
}

export default App;
