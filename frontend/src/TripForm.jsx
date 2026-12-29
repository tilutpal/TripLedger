import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useApp, Form, Field } from "./ui";
import { api, currencies, decimal, minor, upload } from "./api";
export function TripForm({ trip, close }) {
  const [currency, set] = useState(trip?.currency || "INR");
  const go = useNavigate(),
    { notify } = useApp();
  const [saved, remember] = useState(null);
  return (
    <Form
      title={saved ? "Retry cover upload" : trip ? "Save trip" : "Create trip"}
      submit={async ({ cover, budget, ...data }) => {
        const t =
          saved ||
          (await api(
            trip ? "/trips/" + trip.id : "/trips",
            trip ? "PUT" : "POST",
            { ...data, currency, budget: minor(budget, currency) },
          ));
        remember(t);
        if (cover?.size)
          try {
            await upload("/trips/" + t.id, cover, "cover");
          } catch (e) {
            throw Error(
              "Trip saved. " +
                e.message +
                ". Replace or clear the file and retry.",
            );
          }
        notify("Trip saved");
        if (close) close();
        go("/trips/" + t.id);
      }}
    >
      <fieldset className="stack" disabled={!!saved}>
        <Field
          label="Trip name"
          name="name"
          defaultValue={trip?.name}
          maxLength={100}
          placeholder="A week by the sea"
        />
        <Field
          label="Destinations"
          name="destinations"
          defaultValue={trip?.destinations}
          maxLength={500}
          placeholder="Naples, Sorrento, Amalfi"
        />
        <div className="pair">
          <Field
            label="Start date"
            name="start"
            type="date"
            defaultValue={trip?.start}
          />
          <Field
            label="End date"
            name="end"
            type="date"
            defaultValue={trip?.end}
          />
        </div>
        <div className="pair">
          <Field label="Currency">
            <select
              disabled={!!trip}
              value={currency}
              onChange={(e) => set(e.target.value)}
            >
              {currencies.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </Field>
          <Field
            label="Estimated budget"
            name="budget"
            inputMode="decimal"
            defaultValue={trip ? decimal(trip.budget, currency) : ""}
          />
        </div>
        <Field label="Description (optional)">
          <textarea
            name="description"
            defaultValue={trip?.description}
            maxLength={2000}
          />
        </Field>
      </fieldset>
      <Field
        label="Cover photo (optional)"
        type="file"
        name="cover"
        accept="image/jpeg,image/png,image/webp"
        required={false}
      />
    </Form>
  );
}
