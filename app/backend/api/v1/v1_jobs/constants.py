class JobTypes:
    test = 1
    verification_email = 2
    forgot_password = 3
    review_completed = 4
    review_request = 5
    initial_cdi_values = 6
    download_geonode_dataset = 7
    new_user_password_setup = 8
    send_feedback = 9
    # Citizen-science background jobs (Phase E): observer reminder emails and
    # the passwordless magic-link login.
    cs_reminder = 10
    cs_magic_link = 11

    FieldStr = {
        test: "test",
        verification_email: "verification_email",
        forgot_password: "forgot_password",
        review_completed: "review_completed",
        review_request: "review_request",
        initial_cdi_values: "initial_cdi_values",
        download_geonode_dataset: "download_geonode_dataset",
        new_user_password_setup: "new_user_password_setup",
        send_feedback: "send_feedback",
        cs_reminder: "cs_reminder",
        cs_magic_link: "cs_magic_link",
    }


class JobStatus:
    pending = 1
    on_progress = 2
    failed = 3
    done = 4

    FieldStr = {
        pending: "pending",
        on_progress: "on_progress",
        failed: "failed",
        done: "done",
    }
