$(document).ready(function () {

    // Open and close chatbot
    $("#chatbot-toggle").click(function () {
        $("#chatbot-window").toggleClass("active");
    });

    $("#chatbot-close").click(function () {
        $("#chatbot-window").removeClass("active");
    });


    function scrollToBottom() {

        let container = $("#chatbot-messages");

        container.scrollTop(container[0].scrollHeight);
    }


    // Validate URLs
    function safeUrl(value) {

        if (!value || typeof value !== "string") {
            return null;
        }

        try {

            let url = new URL(value, window.location.origin);

            if (url.protocol === "https:" ||
                url.protocol === "http:") {

                return url.href;
            }

        } catch (error) {
            return null;
        }

        return null;
    }


    // Extract YouTube video ID
    function getYouTubeId(url) {

        try {

            let parsed = new URL(url);

            let videoId = null;

            if (parsed.hostname === "youtu.be") {

                videoId = parsed.pathname.split("/")[1];

            } else if ([
                "youtube.com",
                "www.youtube.com",
                "m.youtube.com",
                "youtube-nocookie.com",
                "www.youtube-nocookie.com"
            ].includes(parsed.hostname)) {

                if (parsed.pathname === "/watch") {

                    videoId = parsed.searchParams.get("v");

                } else if (
                    parsed.pathname.startsWith("/embed/") ||
                    parsed.pathname.startsWith("/shorts/")
                ) {

                    videoId = parsed.pathname.split("/")[2];
                }
            }

            if (videoId &&
                /^[a-zA-Z0-9_-]{11}$/.test(videoId)) {

                return videoId;
            }

        } catch (error) {
            return null;
        }

        return null;
    }


    // Generate YouTube thumbnail
    function getYouTubeThumbnail(url) {

        let videoId = getYouTubeId(url);

        if (videoId) {
            return `https://i.ytimg.com/vi/${videoId}/hqdefault.jpg`;
        }

        return null;
    }


    // Display chatbot messages
    function addMessage(message, className, resources = []) {

        let messageDiv = $("<div>")
            .addClass(className);

        if (className === "bot-message") {

            // Render Markdown
            if (
                typeof marked !== "undefined" &&
                typeof DOMPurify !== "undefined"
            ) {

                let html = marked.parse(String(message));

                messageDiv.html(
                    DOMPurify.sanitize(html)
                );

            } else {

                messageDiv.text(message);

                console.warn("Markdown libraries not loaded");
            }


            // Videos already displayed through resource cards
            let displayedVideos = new Set();

            resources.forEach(function (resource) {

                let videoId = getYouTubeId(resource.url);

                if (videoId) {
                    displayedVideos.add(videoId);
                }
            });


            // Existing images in the response
            messageDiv.find("img").each(function () {

                let src = $(this).attr("src") || "";

                let match = src.match(
                    /\/vi\/([a-zA-Z0-9_-]{11})\//
                );

                if (match) {
                    displayedVideos.add(match[1]);
                }

                $(this).on("load", scrollToBottom);

                $(this).on("error", function () {
                    $(this).remove();
                });
            });


            // Process links
            messageDiv.find("a").each(function () {

                let link = $(this);

                let url = safeUrl(link.attr("href"));

                if (!url) {

                    link.removeAttr("href");

                    return;
                }

                link.attr({
                    href: url,
                    target: "_blank",
                    rel: "noopener noreferrer"
                });

                let videoId = getYouTubeId(url);

                // Automatically display video thumbnails
                if (
                    videoId &&
                    !displayedVideos.has(videoId)
                ) {

                    let thumbnail = getYouTubeThumbnail(url);

                    let image = $("<img>")
                        .addClass("chatbot-thumbnail")
                        .attr("src", thumbnail)
                        .attr("alt", link.text())
                        .attr("loading", "lazy");

                    image.on("load", scrollToBottom);

                    image.on("error", function () {
                        $(this).remove();
                    });

                    let thumbnailLink = $("<a>")
                        .attr(
                            "href",
                            `https://www.youtube.com/watch?v=${videoId}`
                        )
                        .attr("target", "_blank")
                        .attr("rel", "noopener noreferrer")
                        .append(image);

                    link.after(thumbnailLink);

                    displayedVideos.add(videoId);
                }
            });

        } else {

            // User messages remain plain text
            messageDiv.text(message);
        }

        $("#chatbot-messages").append(messageDiv);

        scrollToBottom();

        return messageDiv;
    }


    // Display book, video or game resource cards
    function addResource(resource) {

        let card = $("<div>")
            .addClass("resource-card");

        let resourceUrl = safeUrl(resource.url);

        let imageUrl = safeUrl(resource.image);


        // Generate YouTube thumbnail if no image is provided
        if (!imageUrl && resource.type === "video") {

            imageUrl = getYouTubeThumbnail(resourceUrl);
        }


        // Resource image
        if (imageUrl) {

            let image = $("<img>")
                .addClass("resource-image")
                .attr("src", imageUrl)
                .attr("alt", resource.title || "Resource")
                .attr("loading", "lazy");

            image.on("error", function () {
                $(this).remove();
            });

            image.on("load", scrollToBottom);

            if (resource.type === "book") {
                image.addClass("book-cover");
            }

            if (resourceUrl) {

                $("<a>")
                    .attr("href", resourceUrl)
                    .attr("target", "_blank")
                    .attr("rel", "noopener noreferrer")
                    .append(image)
                    .appendTo(card);

            } else {

                card.append(image);
            }
        }


        let body = $("<div>")
            .addClass("resource-body");


        // Resource category
        $("<div>")
            .addClass("resource-type")
            .text(resource.type || "Resource")
            .appendTo(body);


        // Resource title
        $("<div>")
            .addClass("resource-title")
            .text(resource.title)
            .appendTo(body);


        // Resource description
        if (resource.description) {

            $("<div>")
                .addClass("resource-description")
                .text(resource.description)
                .appendTo(body);
        }


        // Resource link
        let buttonText = "View Resource";

        if (resource.type === "video") {
            buttonText = "Watch on YouTube";
        }

        if (resource.type === "book") {
            buttonText = "View Book";
        }

        if (resource.type === "game") {
            buttonText = "View Game";
        }

        if (resourceUrl) {

            $("<a>")
                .addClass("resource-link")
                .attr("href", resourceUrl)
                .attr("target", "_blank")
                .attr("rel", "noopener noreferrer")
                .text(buttonText)
                .appendTo(body);
        }

        card.append(body);

        $("#chatbot-messages").append(card);

        scrollToBottom();
    }


    // Submit user question
    $("#chatbot-form").submit(function (event) {

        event.preventDefault();

        if ($("#chatbot-send").prop("disabled")) {
            return;
        }

        let message = $("#chatbot-input").val().trim();

        if (!message) {
            return;
        }

        addMessage(message, "user-message");

        $("#chatbot-input").val("");

        $("#chatbot-send").prop("disabled", true);

        let loading = addMessage(
            "Thinking...",
            "bot-message"
        );


        $.ajax({

            url: $("#chatbot-form").data("url"),

            type: "POST",

            contentType: "application/json",

            headers: {
                "X-CSRFToken":
                    $("#chatbot-form input[name='csrfmiddlewaretoken']").val()
            },

            data: JSON.stringify({
                message: message
            }),

            success: function (response) {

                loading.remove();

                console.log("Chatbot response:", response);

                let resources = Array.isArray(response.resources)
                    ? response.resources
                    : [];


                // Display AI response
                addMessage(
                    response.answer || "",
                    "bot-message",
                    resources
                );


                // Display resource cards
                resources.forEach(function (resource) {

                    addResource(resource);
                });

                scrollToBottom();
            },

            error: function (xhr) {

                loading.remove();

                console.error("Chatbot error:", xhr.responseText);

                addMessage(
                    "Unable to get an answer. Please try again.",
                    "bot-message"
                );
            },

            complete: function () {

                $("#chatbot-send").prop("disabled", false);

                $("#chatbot-input").focus();
            }
        });
    });

});