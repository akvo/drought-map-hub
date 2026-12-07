import React from "react";
import { Select, Input } from "antd";
import { ACTIVITY_SECTOR_OPTIONS } from "@/static/config";

export default function Step1Identify({
  formData,
  setFormData,
  errors,
  userContext,
}) {
  let sectorOptions = ACTIVITY_SECTOR_OPTIONS.filter(
    (opt) => opt.value !== "all",
  );

  const isReviewer =
    userContext?.role === "reviewer" || userContext?.role === 1;
  if (isReviewer && userContext?.abilities) {
    const updateAbility = userContext.abilities.find(
      (ab) => ab.subject === "Activity" && ab.action === "update",
    );
    const ownSector = updateAbility?.conditions?.sector;
    if (ownSector && ownSector !== "$own") {
      sectorOptions = sectorOptions.filter(
        (opt) => opt.value === Number(ownSector),
      );
    } else if (userContext?.sector) {
      sectorOptions = sectorOptions.filter(
        (opt) => opt.value === Number(userContext.sector),
      );
    }
  }

  return (
    <div className="flex flex-col gap-5 w-full">
      <div className="flex flex-col gap-2">
        <h4 className="text-xl font-medium text-neutral-800 m-0">Identity</h4>
        <p className="text-sm text-neutral-600 m-0">
          Pick the sector and write a clear title + description. Protocol ID is
          auto-generated from the sector on save.
        </p>
      </div>
      <div className="h-px bg-neutral-200 w-full my-1" />

      <div className="flex flex-col gap-1.5">
        <label className="text-sm text-neutral-600 font-semibold">
          Sector *
        </label>
        <Select
          placeholder="Select sector"
          value={formData.sector}
          onChange={(val) => setFormData({ ...formData, sector: val })}
          className="w-full"
          options={sectorOptions}
          status={errors.sector ? "error" : ""}
          disabled={!!formData.protocol_id}
        />
        {errors.sector && (
          <span className="text-xs text-red-500">{errors.sector}</span>
        )}
      </div>

      <div className="flex flex-col gap-1.5">
        <label className="text-sm text-neutral-600 font-semibold">
          Protocol ID
        </label>
        <Input
          placeholder="ID"
          value={formData.protocol_id}
          disabled
          className="w-full bg-neutral-100"
        />
      </div>

      <div className="flex flex-col gap-1.5">
        <label className="text-sm text-neutral-600 font-semibold">
          Title *
        </label>
        <Input
          placeholder="title"
          value={formData.title}
          onChange={(e) => setFormData({ ...formData, title: e.target.value })}
          className="w-full"
          status={errors.title ? "error" : ""}
        />
        {errors.title && (
          <span className="text-xs text-red-500">{errors.title}</span>
        )}
      </div>

      <div className="flex flex-col gap-1.5">
        <label className="text-sm text-neutral-600 font-semibold">
          Description *
        </label>
        <Input.TextArea
          placeholder="please write a description of the activity you are adding."
          value={formData.description}
          onChange={(e) =>
            setFormData({ ...formData, description: e.target.value })
          }
          rows={4}
          className="w-full"
          status={errors.description ? "error" : ""}
        />
        {errors.description && (
          <span className="text-xs text-red-500">{errors.description}</span>
        )}
      </div>
    </div>
  );
}
