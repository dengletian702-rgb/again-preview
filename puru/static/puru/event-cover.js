(() => {
  try {
    const last = JSON.parse(sessionStorage.getItem("puru-selected-cover"));
    if (last?.path !== location.pathname || !last.image.startsWith("data:image/jpeg;base64,")) return;
    const figure = document.querySelector(".selected-cover");
    figure.querySelector("img").src = last.image;
    figure.hidden = false;
  } catch { /* A direct visit uses only the event's managed artwork. */ }
})();
