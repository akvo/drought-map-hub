"use client";

import React from "react";
import { Modal } from "antd";
import { useAdminLabel } from "@/lib/useAdminLabel";

const SubmittedPhotoModal = ({
  open,
  photo,
  onClose,
  defaultAdministration = "",
}) => {
  const adminLabel = useAdminLabel();

  if (!photo) return null;

  return (
    <Modal
      open={open}
      onCancel={onClose}
      footer={null}
      width={650}
      centered
      closeIcon={null}
      styles={{ content: { padding: 0 }, body: { padding: 0 } }}
      destroyOnClose
    >
      <div className="bg-white overflow-hidden text-neutral-800 rounded-none">
        <div className="flex items-center justify-between px-6 py-4 border-b border-neutral-300 bg-white sticky top-0 z-10">
          <h3 className="text-lg font-medium text-neutral-800 m-0">
            Submitted photo
          </h3>
          <button
            onClick={onClose}
            className="text-neutral-500 hover:text-neutral-800 p-1 cursor-pointer bg-transparent border-0 flex items-center justify-center"
            aria-label="Close"
          >
            <svg
              className="w-5 h-5"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth={2}
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M6 18L18 6M6 6l12 12"
              />
            </svg>
          </button>
        </div>

        <div className="relative w-full h-[402px] bg-neutral-100">
          <img
            src={photo.url}
            alt={photo.title || "Observation Photo"}
            className="w-full h-full object-cover"
          />
          <div className="absolute bottom-0 left-0 right-0 bg-gradient-to-b from-transparent to-black/40 pt-24 flex flex-col justify-end pointer-events-none">
            <div className="backdrop-blur-[12px] bg-white/30 border-t border-white/20 px-6 pt-6 pb-8 flex flex-col gap-4">
              <p className="text-white text-[24px] font-bold m-0 leading-[30px]">
                {photo.title || "-"}
              </p>
              <p className="text-white text-[16px] font-normal m-0 leading-[24px]">
                {photo.date || "-"}
              </p>
            </div>
          </div>
        </div>

        <div className="p-6 bg-white border-t border-neutral-300 flex flex-col gap-6">
          <div className="grid grid-cols-2 gap-x-4 gap-y-6">
            <div>
              <div className="text-neutral-500 text-sm font-normal">
                Submitted with
              </div>
              <div className="text-neutral-800 text-base font-medium mt-1">
                {photo.submittedWith || photo.submitted_with || "-"}
              </div>
            </div>
            <div>
              <div className="text-neutral-500 text-sm font-normal">
                Validated by
              </div>
              <div className="text-neutral-800 text-base font-medium mt-1">
                {photo.validatedBy || photo.validated_by || "-"}
              </div>
            </div>
            <div>
              <div className="text-neutral-500 text-sm font-normal">
                {adminLabel.one}
              </div>
              <div className="text-neutral-800 text-base font-medium mt-1">
                {photo.inkhundla || defaultAdministration || "-"}
              </div>
            </div>
            <div>
              <div className="text-neutral-500 text-sm font-normal">
                Citizen scientist
              </div>
              <div className="text-neutral-800 text-base font-medium mt-1">
                {photo.citizenScientist ||
                  photo.citizen_scientist ||
                  photo.author ||
                  "-"}
              </div>
            </div>
            <div>
              <div className="text-neutral-500 text-sm font-normal">
                D1 · Soil moisture
              </div>
              <div className="text-neutral-800 text-base font-medium mt-1">
                {photo.soilMoisture || photo.soil_moisture || "-"}
              </div>
            </div>
            <div>
              <div className="text-neutral-500 text-sm font-normal">
                D2 · Vegetation
              </div>
              <div className="text-neutral-800 text-base font-medium mt-1">
                {photo.vegetation || "-"}
              </div>
            </div>
            <div className="col-span-2">
              <div className="text-neutral-500 text-sm font-normal">
                GPS (Kobo device capture)
              </div>
              <div className="text-neutral-800 text-base font-medium mt-1">
                {photo.gps || "-"}
              </div>
            </div>
          </div>
        </div>
      </div>
    </Modal>
  );
};

export default SubmittedPhotoModal;
