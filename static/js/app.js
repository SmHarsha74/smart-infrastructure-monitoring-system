/* ==========================================================
   SmartInfra Monitor — shared UI behaviour
   ========================================================== */

(function () {
    "use strict";

    /* ------------------------------------------------------
       Mobile sidebar
       ------------------------------------------------------ */

    var shell = document.getElementById("appShell");
    var menuToggle = document.getElementById("menuToggle");
    var backdrop = document.getElementById("navBackdrop");

    function closeNav() {
        if (shell) {
            shell.classList.remove("nav-open");
        }
    }

    if (menuToggle && shell) {
        menuToggle.addEventListener("click", function () {
            shell.classList.toggle("nav-open");
        });
    }

    if (backdrop) {
        backdrop.addEventListener("click", closeNav);
    }

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            closeNav();
        }
    });

    /* ------------------------------------------------------
       Auto-dismiss flash messages
       ------------------------------------------------------ */

    document.querySelectorAll(".flash").forEach(function (flash) {
        var close = flash.querySelector(".flash-close");

        if (close) {
            close.addEventListener("click", function () {
                flash.remove();
            });
        }

        window.setTimeout(function () {
            if (!flash.isConnected) return;
            flash.style.transition = "opacity .3s ease, transform .3s ease";
            flash.style.opacity = "0";
            flash.style.transform = "translateY(-4px)";
            window.setTimeout(function () {
                flash.remove();
            }, 320);
        }, 7000);
    });

    /* ------------------------------------------------------
       Password visibility toggles
       ------------------------------------------------------ */

    document.querySelectorAll("[data-toggle-password]").forEach(function (button) {
        button.addEventListener("click", function () {
            var targetId = button.getAttribute("data-toggle-password");
            var input = document.getElementById(targetId);

            if (!input) return;

            var show = input.type === "password";
            input.type = show ? "text" : "password";
            button.textContent = show ? "Hide" : "Show";
            button.setAttribute(
                "aria-label",
                (show ? "Hide " : "Show ") +
                    (input.labels && input.labels[0]
                        ? input.labels[0].textContent.trim()
                        : "password")
            );
        });
    });

    /* ------------------------------------------------------
       Collapsible panels (create project form, etc.)
       ------------------------------------------------------ */

    document.querySelectorAll("[data-toggle]").forEach(function (trigger) {
        trigger.addEventListener("click", function () {
            var target = document.getElementById(
                trigger.getAttribute("data-toggle")
            );

            if (!target) return;

            var isOpen = target.classList.toggle("is-open");
            trigger.setAttribute("aria-expanded", isOpen ? "true" : "false");

            if (isOpen) {
                target.scrollIntoView({ behavior: "smooth", block: "nearest" });

                var focusTarget = target.querySelector(
                    "input:not([type=hidden]), select, textarea"
                );

                if (focusTarget) {
                    window.setTimeout(function () {
                        focusTarget.focus({ preventScroll: true });
                    }, 220);
                }
            }
        });
    });

    document.querySelectorAll("[data-close]").forEach(function (trigger) {
        trigger.addEventListener("click", function () {
            var target = document.getElementById(
                trigger.getAttribute("data-close")
            );

            if (target) {
                target.classList.remove("is-open");

                var opener = document.querySelector(
                    '[data-toggle="' + target.id + '"]'
                );

                if (opener) {
                    opener.setAttribute("aria-expanded", "false");
                    opener.focus();
                }
            }
        });
    });

    /* ------------------------------------------------------
       Generic client-side card filter
       Usage: elements with data-filter-target + search input
       ------------------------------------------------------ */

    function setupFilter(options) {
        var input = document.querySelector(options.search);
        var typeSelect = options.type ? document.querySelector(options.type) : null;
        var cards = Array.from(document.querySelectorAll(options.item));
        var counter = options.counter
            ? document.querySelector(options.counter)
            : null;
        var empty = options.empty ? document.querySelector(options.empty) : null;

        if (!input || !cards.length) return;

        function apply() {
            var query = input.value.trim().toLowerCase();
            var type = typeSelect ? typeSelect.value : "all";
            var visible = 0;

            cards.forEach(function (card) {
                var haystack = (card.getAttribute("data-search") || "").toLowerCase();
                var cardType = (card.getAttribute("data-type") || "").toLowerCase();

                var matchesText = haystack.indexOf(query) !== -1;
                var matchesType =
                    type === "all" ||
                    cardType === type.toLowerCase();
                var show = matchesText && matchesType;

                card.style.display = show ? "" : "none";

                if (show) visible++;
            });

            if (counter) {
                counter.textContent =
                    visible + (visible === 1 ? " item" : " items");
            }

            if (empty) {
                empty.style.display =
                    cards.length > 0 && visible === 0 ? "flex" : "none";
            }
        }

        input.addEventListener("input", apply);
        if (typeSelect) typeSelect.addEventListener("change", apply);

        if (options.clear) {
            var clear = document.querySelector(options.clear);

            if (clear) {
                clear.addEventListener("click", function () {
                    input.value = "";
                    if (typeSelect) typeSelect.value = "all";
                    apply();
                });
            }
        }

        apply();
    }

    setupFilter({
        search: "#projectSearch",
        type: "#statusFilter",
        item: "[data-project-card]",
        counter: "#projectCount",
        empty: "#projectNoResults",
        clear: "#clearProjectFilters"
    });

    setupFilter({
        search: "#mediaSearch",
        type: "#typeFilter",
        item: "[data-media-card]",
        counter: "#resultCount",
        empty: "#noResults",
        clear: "#clearFilters"
    });

    /* ------------------------------------------------------
       Upload dropzone preview
       ------------------------------------------------------ */

    var fileInput = document.querySelector("[data-file-input]");
    var dropzone = document.querySelector("[data-dropzone]");
    var preview = document.querySelector("[data-file-preview]");
    var previewName = document.querySelector("[data-file-name]");
    var previewImage = document.querySelector("[data-preview-image]");
    var previewVideo = document.querySelector("[data-preview-video]");

    function highlightDropzone(active) {
        if (dropzone) {
            dropzone.classList.toggle("is-dragging", active);
        }
    }

    if (dropzone) {
        ["dragenter", "dragover"].forEach(function (eventName) {
            dropzone.addEventListener(eventName, function (event) {
                event.preventDefault();
                highlightDropzone(true);
            });
        });

        ["dragleave", "drop"].forEach(function (eventName) {
            dropzone.addEventListener(eventName, function (event) {
                event.preventDefault();
                highlightDropzone(false);
            });
        });

        dropzone.addEventListener("drop", function (event) {
            if (!fileInput || !event.dataTransfer.files.length) return;

            fileInput.files = event.dataTransfer.files;
            fileInput.dispatchEvent(new Event("change"));
        });
    }

    function clearPreview() {
        if (previewImage) previewImage.removeAttribute("src");
        if (previewVideo) {
            previewVideo.pause();
            previewVideo.removeAttribute("src");
        }
    }

    if (fileInput) {
        fileInput.addEventListener("change", function () {
            var file = fileInput.files && fileInput.files[0];

            if (!file || !preview) {
                if (preview) preview.classList.remove("is-visible");
                return;
            }

            if (previewName) {
                previewName.textContent = file.name;
            }

            var type = (file.type || "").toLowerCase();

            preview.classList.add("is-visible");

            clearPreview();

            if (type.indexOf("image/") === 0 && previewImage) {
                if (previewVideo) previewVideo.style.display = "none";
                previewImage.style.display = "block";
                previewImage.src = URL.createObjectURL(file);
            } else if (type.indexOf("video/") === 0 && previewVideo) {
                if (previewImage) previewImage.style.display = "none";
                previewVideo.style.display = "block";
                previewVideo.src = URL.createObjectURL(file);
            } else {
                if (previewImage) previewImage.style.display = "none";
                if (previewVideo) previewVideo.style.display = "none";
            }
        });
    }

    /* ------------------------------------------------------
       Project filter from gallery dropdown
       ------------------------------------------------------ */

    var projectFilter = document.getElementById("projectFilter");
    var projectFilterForm = document.getElementById("projectFilterForm");

    if (projectFilter && projectFilterForm) {
        projectFilter.addEventListener("change", function () {
            projectFilterForm.submit();
        });
    }

    /* ------------------------------------------------------
       Confirm destructive actions
       ------------------------------------------------------ */

    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
        form.addEventListener("submit", function (event) {
            if (!window.confirm(form.getAttribute("data-confirm"))) {
                event.preventDefault();
            }
        });
    });

    /* ------------------------------------------------------
       Prime the AI analysis submit button
       ------------------------------------------------------ */

    document.querySelectorAll("form[data-busy-label]").forEach(function (form) {
        form.addEventListener("submit", function () {
            var button = form.querySelector('button[type="submit"]');

            if (button) {
                button.disabled = true;
                button.textContent = form.getAttribute("data-busy-label");
            }
        });
    });
    /* ------------------------------------------------------
       Alert centre: search, severity filter, and sorting
       ------------------------------------------------------ */

    function setupAlertView() {
        var list = document.getElementById("alertList");
        if (!list) return;

        var cards = Array.from(list.querySelectorAll("[data-alert-card]"));
        if (!cards.length) return;

        var search = document.getElementById("alertSearch");
        var sort = document.getElementById("alertSort");
        var count = document.getElementById("alertVisibleCount");
        var empty = document.getElementById("alertNoResults");
        var filterGroup = document.getElementById("alertSeverityFilter");
        var buttons = filterGroup
            ? Array.from(filterGroup.querySelectorAll("button[data-severity]"))
            : [];
        var severity = "all";
        var originalOrder = cards.slice();

        function cardValue(card, key) {
            return (card.getAttribute("data-" + key) || "").toLowerCase();
        }

        function sortCards(mode) {
            var ordered = cards.slice();

            if (mode === "name") {
                ordered.sort(function (a, b) {
                    return cardValue(a, "name").localeCompare(cardValue(b, "name"));
                });
            } else if (mode === "progress") {
                ordered.sort(function (a, b) {
                    return (
                        parseInt(cardValue(a, "progress"), 10) -
                        parseInt(cardValue(b, "progress"), 10)
                    );
                });
            } else {
                ordered.sort(function (a, b) {
                    return (
                        parseInt(cardValue(b, "priority"), 10) -
                        parseInt(cardValue(a, "priority"), 10)
                    );
                });
            }

            ordered.forEach(function (card) {
                list.appendChild(card);
            });
        }

        function apply() {
            var query = search ? search.value.trim().toLowerCase() : "";
            var visible = 0;

            cards.forEach(function (card) {
                var matchesText =
                    !query || cardValue(card, "search").indexOf(query) !== -1;
                var matchesSeverity =
                    severity === "all" || cardValue(card, "severity") === severity;
                var show = matchesText && matchesSeverity;

                card.style.display = show ? "" : "none";

                if (show) visible++;
            });

            if (count) {
                count.textContent =
                    "Showing " + visible + " of " + cards.length +
                    (cards.length === 1 ? " alert" : " alerts");
            }

            if (empty) {
                empty.style.display = visible === 0 ? "flex" : "none";
            }
        }

        if (search) {
            search.addEventListener("input", apply);
        }

        buttons.forEach(function (button) {
            button.addEventListener("click", function () {
                severity = (button.getAttribute("data-severity") || "all").toLowerCase();

                buttons.forEach(function (item) {
                    var active = item === button;
                    item.classList.toggle("is-active", active);
                    item.setAttribute("aria-pressed", active ? "true" : "false");
                });

                apply();
            });
        });

        if (sort) {
            sort.addEventListener("change", function () {
                if (sort.value === "priority") {
                    originalOrder.forEach(function (card) {
                        list.appendChild(card);
                    });
                } else {
                    sortCards(sort.value);
                }

                apply();
            });
        }

        apply();
    }

    setupAlertView();

    /* ------------------------------------------------------
       Settings choice cards (radio selection state)
       ------------------------------------------------------ */

    function setupChoiceCards() {
        var cards = Array.from(document.querySelectorAll(".choice-card"));

        if (!cards.length) return;

        function sync() {
            cards.forEach(function (card) {
                var input = card.querySelector("input");

                if (!input) return;

                card.classList.toggle("is-selected", input.checked);
            });
        }

        cards.forEach(function (card) {
            var input = card.querySelector("input");

            if (input) {
                input.addEventListener("change", function () {
                    if (input.name === "accent") {
                        document.documentElement.setAttribute(
                            "data-accent",
                            input.value
                        );
                    }

                    if (input.name === "density") {
                        document.documentElement.setAttribute(
                            "data-density",
                            input.value
                        );
                    }

                    sync();
                });
            }
        });

        sync();
    }

    setupChoiceCards();

    /* ------------------------------------------------------
       Settings section navigation highlight
       ------------------------------------------------------ */

    function setupSettingsNav() {
        var nav = document.querySelector(".settings-nav");

        if (!nav) return;

        var links = Array.from(nav.querySelectorAll('a[href^="#"]'));
        var sections = links
            .map(function (link) {
                return document.querySelector(link.getAttribute("href"));
            })
            .filter(Boolean);

        if (!sections.length) return;

        function setActive(id) {
            links.forEach(function (link) {
                var active = link.getAttribute("href") === "#" + id;
                link.classList.toggle("is-active", active);

                if (active) {
                    link.setAttribute("aria-current", "true");
                } else {
                    link.removeAttribute("aria-current");
                }
            });
        }

        var ticking = false;

        function updateActive() {
            var offset = 150;
            var current = sections[0];

            sections.forEach(function (section) {
                if (section.getBoundingClientRect().top <= offset) {
                    current = section;
                }
            });

            if (current) {
                setActive(current.id);
            }

            ticking = false;
        }

        window.addEventListener(
            "scroll",
            function () {
                if (ticking) return;

                ticking = true;
                window.requestAnimationFrame(updateActive);
            },
            { passive: true }
        );

        links.forEach(function (link) {
            link.addEventListener("click", function () {
                setActive(link.getAttribute("href").slice(1));
            });
        });

        updateActive();
    }

    setupSettingsNav();
})();
