"use client";

import { useCallback, useEffect, useState } from "react";
import { Button, Form, message, Modal, Skeleton } from "antd";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { PasswordInput, SubmitButton } from "@/components";
import { api } from "@/lib";

const { useForm } = Form;

const AuthCard = ({ title, subtitle, children }) => (
  <div className="w-full flex-1 flex flex-row items-center justify-center py-16">
    <div className="w-[360px] max-w-full mx-auto flex flex-col gap-8">
      <div className="flex flex-col gap-3 text-center">
        <h1 className="text-[28px] leading-[42px] font-bold text-[#333333]">
          {title}
        </h1>
        {subtitle && <p className="text-sm text-[#606060]">{subtitle}</p>}
      </div>
      {children}
    </div>
  </div>
);

const ResetPasswordPage = ({ searchParams }) => {
  const [loading, setLoading] = useState(true);
  const [isVerified, setIsVerified] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const router = useRouter();
  const [form] = useForm();
  const { code } = searchParams;

  const verifyToken = useCallback(async () => {
    try {
      const { message: res } = await api(
        "GET",
        `/auth/verify-password-code?code=${code}`,
      );

      if (res === "OK") {
        setLoading(false);
        setIsVerified(true);
      } else {
        setLoading(false);
        setIsVerified(false);
        console.error("Failed to verify code");
      }
    } catch (error) {
      console.error("Error verifying code:", error);
      setLoading(false);
      setIsVerified(false);
    }
  }, [code]);

  useEffect(() => {
    verifyToken();
  }, [verifyToken]);

  const onFinish = async (values) => {
    setSubmitting(true);
    const req = await fetch(`/api/v1/auth/reset-password?code=${code}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(values),
    });
    if (req.ok) {
      Modal.success({
        content: "Your password has been successfully reset.",
        onOk: () => {
          router.push("/login");
        },
      });
      setSubmitting(false);
    } else {
      const { message: errorMessage } = await req.json();
      message.error(errorMessage);
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <AuthCard title="Reset password">
        <Skeleton active paragraph={{ rows: 3 }} />
      </AuthCard>
    );
  }

  if (!code || !isVerified) {
    return (
      <AuthCard
        title="Reset password"
        subtitle="The link you used is invalid or has expired."
      >
        <Button
          type="primary"
          htmlType="button"
          onClick={() => router.push("/forgot-password")}
          block
        >
          Request new link
        </Button>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title="Reset password"
      subtitle="Enter your new password below to reset it."
    >
      <Form
        layout="vertical"
        name="reset-password"
        form={form}
        onFinish={onFinish}
      >
        {(_, formInstance) => (
          <>
            <PasswordInput.WithRules
              label="Password"
              placeholder="New Password"
              errors={formInstance.getFieldError("password")}
            />
            <PasswordInput
              label="Confirm Password"
              name="confirm_password"
              rules={[
                {
                  required: true,
                },
              ]}
              placeholder="Confirm new password"
            />
            <SubmitButton form={form} loading={submitting} block>
              Reset Password
            </SubmitButton>
            <div className="mt-4 text-center">
              <Link href="/login" className="text-sm text-primary">
                Back to login
              </Link>
            </div>
          </>
        )}
      </Form>
    </AuthCard>
  );
};

export default ResetPasswordPage;
