// Сгенерировано `npm run gen:api`. Не редактировать вручную.

export interface paths {
    "/auth/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Auth:Cookie.Login */
        post: operations["auth_cookie_login_auth_login_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Auth:Cookie.Logout */
        post: operations["auth_cookie_logout_auth_logout_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/register": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Register:Register */
        post: operations["register_register_auth_register_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/users/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Me */
        get: operations["me_users_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/account": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Delete Account
         * @description Удаляет документы, чаты, индексы, настройки и самого пользователя. Нужен пароль.
         */
        delete: operations["delete_account_account_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/eval/latest": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Latest Eval */
        get: operations["latest_eval_eval_latest_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Documents */
        get: operations["list_documents_documents_get"];
        put?: never;
        /** Upload Document */
        post: operations["upload_document_documents_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Settings */
        get: operations["get_settings_settings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Update Settings */
        patch: operations["update_settings_settings_patch"];
        trace?: never;
    };
    "/export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Export Data */
        get: operations["export_data_export_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/compare": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Compare Documents */
        post: operations["compare_documents_compare_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/documents/{document_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Document */
        get: operations["get_document_documents__document_id__get"];
        put?: never;
        post?: never;
        /** Delete Document */
        delete: operations["delete_document_documents__document_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/documents/{document_id}/chat": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Chat */
        get: operations["get_chat_documents__document_id__chat_get"];
        put?: never;
        /** Ask */
        post: operations["ask_documents__document_id__chat_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AccountDeletion */
        AccountDeletion: {
            /** Password */
            password: string;
        };
        /** Amount */
        Amount: {
            /** Clause Id */
            clause_id: string;
            /** Quote */
            quote: string;
            /**
             * Verified
             * @default false
             */
            verified: boolean;
            /** Label */
            label: string;
            /** Value */
            value: number | null;
            /** Currency */
            currency: string | null;
        };
        /** Analysis */
        Analysis: {
            /** Parties */
            parties: components["schemas"]["Party"][];
            /** Amounts */
            amounts: components["schemas"]["Amount"][];
            /** Deadlines */
            deadlines: components["schemas"]["Deadline"][];
            /** Obligations */
            obligations: components["schemas"]["Obligation"][];
            /** Risks */
            risks: components["schemas"]["Risk"][];
            /** Conflicts */
            conflicts: components["schemas"]["Conflict"][];
            /** Risk Score */
            readonly risk_score: number;
            /**
             * Grounded Ratio
             * @description Доля элементов с подтверждённой цитатой; None, если элементов нет.
             */
            readonly grounded_ratio: number | null;
        };
        /** Body_auth_cookie_login_auth_login_post */
        Body_auth_cookie_login_auth_login_post: {
            /** Grant Type */
            grant_type?: string | null;
            /** Username */
            username: string;
            /**
             * Password
             * Format: password
             */
            password: string;
            /**
             * Scope
             * @default
             */
            scope: string;
            /** Client Id */
            client_id?: string | null;
            /**
             * Client Secret
             * Format: password
             */
            client_secret?: string | null;
        };
        /** Body_compare_documents_compare_post */
        Body_compare_documents_compare_post: {
            /** Old File */
            old_file?: string | null;
            /** New File */
            new_file?: string | null;
            /**
             * Consent
             * @default
             */
            consent: string;
        };
        /** Body_upload_document_documents_post */
        Body_upload_document_documents_post: {
            /** File */
            file?: string | null;
            /**
             * Consent
             * @default
             */
            consent: string;
        };
        /** ChatMessage */
        ChatMessage: {
            /**
             * Role
             * @enum {string}
             */
            role: "user" | "bot";
            /** Text */
            text: string;
            /**
             * Found
             * @default true
             */
            found: boolean;
            /**
             * Citations
             * @default []
             */
            citations: components["schemas"]["Citation"][];
        };
        /** ChatRequest */
        ChatRequest: {
            /** Question */
            question: string;
        };
        /** ChatResponse */
        ChatResponse: {
            /** Question */
            question: string;
            reply: components["schemas"]["ChatMessage"];
            /** Mapping */
            mapping: {
                [key: string]: string;
            };
        };
        /**
         * Citation
         * @description Источник ответа в чате.
         */
        Citation: {
            /** Clause Id */
            clause_id: string;
            /** Quote */
            quote: string;
            /**
             * Verified
             * @default false
             */
            verified: boolean;
        };
        /**
         * ClauseChange
         * @description clause_id ставит сервер по сопоставлению пунктов, цитаты — модель.
         */
        ClauseChange: {
            /** Change Id */
            change_id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "changed" | "added" | "removed";
            /** Old Clause Id */
            old_clause_id: string | null;
            /** New Clause Id */
            new_clause_id: string | null;
            /** Segments */
            segments: components["schemas"]["DiffSegment"][];
            /**
             * Summary
             * @default
             */
            summary: string;
            /**
             * Why It Matters
             * @default
             */
            why_it_matters: string;
            /**
             * Old Quote
             * @default
             */
            old_quote: string;
            /**
             * New Quote
             * @default
             */
            new_quote: string;
            /**
             * Verified
             * @default false
             */
            verified: boolean;
        };
        /** ClauseOut */
        ClauseOut: {
            /** Clause Id */
            clause_id: string;
            /** Text */
            text: string;
        };
        /** CompareResponse */
        CompareResponse: {
            /** Changes */
            changes: components["schemas"]["ClauseChange"][];
            /** Risk Changes */
            risk_changes: components["schemas"]["RiskChange"][];
            /** Old Score */
            old_score: number;
            /** New Score */
            new_score: number;
            /** Unchanged */
            unchanged: number;
            /** Mapping */
            mapping: {
                [key: string]: string;
            };
        };
        /**
         * Conflict
         * @description Противоречие между двумя пунктами: подтверждены должны быть обе цитаты.
         */
        Conflict: {
            /** Clause Id */
            clause_id: string;
            /** Quote */
            quote: string;
            /**
             * Verified
             * @default false
             */
            verified: boolean;
            /** Description */
            description: string;
            /** Other Clause Id */
            other_clause_id: string;
            /** Other Quote */
            other_quote: string;
            /**
             * Other Verified
             * @default false
             */
            other_verified: boolean;
        };
        /** Deadline */
        Deadline: {
            /** Clause Id */
            clause_id: string;
            /** Quote */
            quote: string;
            /**
             * Verified
             * @default false
             */
            verified: boolean;
            /** Label */
            label: string;
            /** Value */
            value: string;
        };
        /** DiffSegment */
        DiffSegment: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "same" | "removed" | "added";
            /** Text */
            text: string;
        };
        /** DocumentDetail */
        DocumentDetail: {
            /** Id */
            id: string;
            /** Name */
            name: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /** Risk Score */
            risk_score: number;
            /** Risk Count */
            risk_count: number;
            /**
             * Doc Type
             * @enum {string}
             */
            doc_type: "rent" | "service" | "invoice" | "other";
            /** Clauses */
            clauses: components["schemas"]["ClauseOut"][];
            analysis: components["schemas"]["Analysis"];
        };
        /** DocumentSummary */
        DocumentSummary: {
            /** Id */
            id: string;
            /** Name */
            name: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /** Risk Score */
            risk_score: number;
            /** Risk Count */
            risk_count: number;
            /**
             * Doc Type
             * @enum {string}
             */
            doc_type: "rent" | "service" | "invoice" | "other";
        };
        /** ErrorModel */
        ErrorModel: {
            /** Detail */
            detail: string | {
                [key: string]: string;
            };
        };
        /** EvalCell */
        EvalCell: {
            /** Value */
            value: number | null;
            /** Num */
            num: number;
            /** Den */
            den: number;
        };
        /** EvalJudge */
        EvalJudge: {
            /** Checked */
            checked: number;
            /** Agreed */
            agreed: number;
        };
        /** EvalMeta */
        EvalMeta: {
            /** Model */
            model: string;
            /** Documents */
            documents: number;
            /** Questions */
            questions: number;
            /**
             * Date
             * Format: date-time
             */
            date: string;
        };
        /** EvalMetric */
        EvalMetric: {
            /** Key */
            key: string;
            /** Label */
            label: string;
            baseline: components["schemas"]["EvalCell"];
            pipeline: components["schemas"]["EvalCell"];
        };
        /**
         * EvalReport
         * @description Только сводные цифры: примеры ошибок с цитатами из отчёта наружу не отдаются.
         */
        EvalReport: {
            meta: components["schemas"]["EvalMeta"];
            /** Metrics */
            metrics: components["schemas"]["EvalMetric"][];
            judge: components["schemas"]["EvalJudge"];
        };
        /**
         * Export
         * @description Всё, что сервер хранит о пользователе, кроме хэша пароля и векторов поиска.
         */
        Export: {
            /** Email */
            email: string;
            /**
             * Exported At
             * Format: date-time
             */
            exported_at: string;
            /** Retention Days */
            retention_days: number | null;
            /** Documents */
            documents: components["schemas"]["ExportedDocument"][];
        };
        /** ExportedDocument */
        ExportedDocument: {
            /** Id */
            id: string;
            /** Name */
            name: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /** Clauses */
            clauses: components["schemas"]["ClauseOut"][];
            analysis: components["schemas"]["Analysis"];
            /** Chat */
            chat: components["schemas"]["ChatMessage"][];
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** Obligation */
        Obligation: {
            /** Clause Id */
            clause_id: string;
            /** Quote */
            quote: string;
            /**
             * Verified
             * @default false
             */
            verified: boolean;
            /** Party */
            party: string;
            /** Description */
            description: string;
        };
        /** Party */
        Party: {
            /** Clause Id */
            clause_id: string;
            /** Quote */
            quote: string;
            /**
             * Verified
             * @default false
             */
            verified: boolean;
            /** Role */
            role: string;
            /** Name */
            name: string;
        };
        /**
         * Risk
         * @description Один пункт может нести несколько рисков разных категорий; severity — самая высокая.
         */
        Risk: {
            /** Clause Id */
            clause_id: string;
            /** Quote */
            quote: string;
            /**
             * Verified
             * @default false
             */
            verified: boolean;
            /** Categories */
            categories: ("non_refundable" | "hidden_fee" | "unilateral_change" | "unequal_termination" | "auto_renewal" | "penalty" | "vague_term")[];
            /**
             * Severity
             * @enum {string}
             */
            severity: "high" | "med";
            /** Explanation */
            explanation: string;
        };
        /** RiskChange */
        RiskChange: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "appeared" | "disappeared" | "changed";
            /** Old Clause Id */
            old_clause_id: string | null;
            /** New Clause Id */
            new_clause_id: string | null;
            old: components["schemas"]["Risk"] | null;
            new: components["schemas"]["Risk"] | null;
        };
        /**
         * Settings
         * @description retention_days = None: пользователь не выбирал, действует default_hours.
         */
        Settings: {
            /** Retention Days */
            retention_days: (1 | 7 | 30) | null;
            /** Default Hours */
            default_hours: number;
        };
        /** SettingsUpdate */
        SettingsUpdate: {
            /**
             * Retention Days
             * @enum {integer}
             */
            retention_days: 1 | 7 | 30;
        };
        /** UploadResponse */
        UploadResponse: {
            /** Id */
            id: string;
            /** Name */
            name: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /** Risk Score */
            risk_score: number;
            /** Risk Count */
            risk_count: number;
            /**
             * Doc Type
             * @enum {string}
             */
            doc_type: "rent" | "service" | "invoice" | "other";
            /** Clauses */
            clauses: components["schemas"]["ClauseOut"][];
            analysis: components["schemas"]["Analysis"];
            /** Mapping */
            mapping: {
                [key: string]: string;
            };
        };
        /** UserCreate */
        UserCreate: {
            /**
             * Email
             * Format: email
             */
            email: string;
            /** Password */
            password: string;
            /**
             * Is Active
             * @default true
             */
            is_active: boolean | null;
            /**
             * Is Superuser
             * @default false
             */
            is_superuser: boolean | null;
            /**
             * Is Verified
             * @default false
             */
            is_verified: boolean | null;
        };
        /** UserRead */
        UserRead: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Email
             * Format: email
             */
            email: string;
            /**
             * Is Active
             * @default true
             */
            is_active: boolean;
            /**
             * Is Superuser
             * @default false
             */
            is_superuser: boolean;
            /**
             * Is Verified
             * @default false
             */
            is_verified: boolean;
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    auth_cookie_login_auth_login_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/x-www-form-urlencoded": components["schemas"]["Body_auth_cookie_login_auth_login_post"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description No Content */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorModel"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    auth_cookie_logout_auth_logout_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description No Content */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing token or inactive user. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    register_register_auth_register_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UserCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserRead"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorModel"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    me_users_me_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserRead"];
                };
            };
        };
    };
    delete_account_account_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AccountDeletion"];
            };
        };
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    latest_eval_eval_latest_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EvalReport"];
                };
            };
        };
    };
    list_documents_documents_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DocumentSummary"][];
                };
            };
        };
    };
    upload_document_documents_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: {
            content: {
                "multipart/form-data": components["schemas"]["Body_upload_document_documents_post"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UploadResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_settings_settings_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Settings"];
                };
            };
        };
    };
    update_settings_settings_patch: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SettingsUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Settings"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    export_data_export_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Export"];
                };
            };
        };
    };
    compare_documents_compare_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: {
            content: {
                "multipart/form-data": components["schemas"]["Body_compare_documents_compare_post"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CompareResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_document_documents__document_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DocumentDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_document_documents__document_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_chat_documents__document_id__chat_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChatMessage"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ask_documents__document_id__chat_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChatRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChatResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}
