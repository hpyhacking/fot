for (const button of document.querySelectorAll(".suggestions button")) {
    button.addEventListener("click", () => {
        const field = button.dataset.field;
        const input = button.form.elements.namedItem(`value-${field}`);
        button.form.elements.namedItem(`mode-${field}`).value = "set";
        input.value = button.dataset.value;
        input.focus();
    });
}

for (const select of document.querySelectorAll("select[data-classification-field]")) {
    select.addEventListener("change", () => {
        const mode = select.form.elements.namedItem(`mode-${select.dataset.classificationField}`);
        mode.value = select.value ? "set" : "keep";
    });
}
