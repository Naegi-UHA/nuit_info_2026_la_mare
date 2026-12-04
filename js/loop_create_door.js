function createDoors(exhibitions, container) {
  const categories = [
    ...new Set(exhibitions.map((exhibition) => exhibition.category).filter(Boolean)),
  ];
  const fragment = document.createDocumentFragment();

  categories.forEach((category) => {
    const categoryElement = document.createElement("div");
    categoryElement.classList.add("categorie");

    const title = document.createElement("h2");
    title.classList.add("topTitle");
    title.textContent = category;

    const door = document.createElement("a");
    door.classList.add("door");
    door.href = `objets.html?${new URLSearchParams({
      categorie: category,
    })}`;

    const image = document.createElement("img");
    image.src = "/images/door.png";
    image.alt = `Porte vers la catégorie ${category}`;
    door.append(image);

    const carpet = document.createElement("div");
    carpet.classList.add("tapis");

    categoryElement.append(title, door, carpet);
    fragment.append(categoryElement);
  });

  container.append(fragment);
}

function displayPosts(exhibitions, container) {
  const params = new URLSearchParams(window.location.search);
  const category = params.get("categorie");
  const template = container.querySelector(".categorie");
  if (!template) {
    throw new Error("Un modèle de projet est requis dans le conteneur.");
  }

  const posts = exhibitions
    .map((post, index) => ({ post, index }))
    .filter(({ post }) => post.category === category)
    .sort(
      ({ post: first, index: firstIndex }, { post: second, index: secondIndex }) =>
        Number(first.date) - Number(second.date) || firstIndex - secondIndex,
    );
  const fragment = document.createDocumentFragment();

  container.textContent = "";
  if (!category) {
    container.textContent = "Choisis une catégorie depuis le couloir.";
    return;
  }

  posts.forEach(({ post }) => {
    const item = template.cloneNode(true);
    item.hidden = false;
    item.dataset.texte = post.desc || "";

    const title = item.querySelector(".titleProjet h2");
    title.textContent = post.title || "Sans titre";

    const image = item.querySelector(".objet");
    if (post.img) {
      image.src = "/"+post.img;
      image.alt = post.title || "Image de l'exposition";
      image.hidden = false;
    } else {
      image.removeAttribute("src");
      image.alt = "";
      image.hidden = true;
    }

    fragment.append(item);
  });

  if (posts.length === 0) {
    container.textContent = "Aucun post pour cette catégorie.";
    return;
  }

  container.append(fragment);
}

function displayExhibition(exhibitions, container) {
  const id = new URLSearchParams(window.location.search).get("id");
  const index = id === null ? -1 : Number(id);
  const exhibition = Number.isInteger(index) ? exhibitions[index] : null;

  if (!exhibition) {
    container.textContent = "Exposition introuvable.";
    return;
  }

  container.querySelector("#exhibition-heading").textContent =
    `${exhibition.category} — ${exhibition.date}`;
  container.querySelector("#exhibition-title").textContent =
    exhibition.title || "Sans titre";
  container.querySelector("#exhibition-description").textContent =
    exhibition.desc || "";

  const image = container.querySelector("#exhibition-image");
  if (exhibition.img) {
    image.src = exhibition.img;
    image.alt = exhibition.title || "";
    image.hidden = false;
  } else {
    image.hidden = true;
  }

  document.title = exhibition.title || "Exposition";
}

async function loadExhibitions(
  categoriesContainer,
  postsContainer,
  exhibitionContainer,
) {
  if (!categoriesContainer && !postsContainer && !exhibitionContainer) {
    throw new Error("Un conteneur d'expositions est requis.");
  }

  const response = await fetch("../data.json");
  if (!response.ok) {
    throw new Error(`Impossible de charger data.json (${response.status}).`);
  }

  const exhibitions = await response.json();
  if (!Array.isArray(exhibitions)) {
    throw new TypeError("data.json doit contenir un tableau d'expositions.");
  }

  if (categoriesContainer) {
    createDoors(exhibitions, categoriesContainer);
  }
  if (postsContainer) {
    displayPosts(exhibitions, postsContainer);
  }
  if (exhibitionContainer) {
    displayExhibition(exhibitions, exhibitionContainer);
  }
}
