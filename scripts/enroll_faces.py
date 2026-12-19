"""Registers people from photos: media/enroll/<name>/*.jpg

Each photo should show the person's face; with several faces, the largest is used.
    python scripts/enroll_faces.py --config config/canuseeme.yaml
"""

import argparse
from pathlib import Path

import cv2

from canuseeme_core.config import default_config_path, load_config
from canuseeme_core.memory.store import MemoryStore
from canuseeme_core.perception.faces import FaceAnalyzer

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    parser.add_argument("--folder", default="media/enroll")
    args = parser.parse_args()

    config = load_config(args.config, default=default_config_path("canuseeme.yaml"))
    memory = MemoryStore(config.memory)
    analyzer = FaceAnalyzer(config.vision.faces)

    for person_dir in sorted(p for p in Path(args.folder).iterdir() if p.is_dir()):
        name = person_dir.name
        person = memory.find_person_by_name(name)
        person_id = person.id if person else memory.create_person(name)

        added = 0
        for image_path in sorted(person_dir.iterdir()):
            if image_path.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            image = cv2.imread(str(image_path))
            faces = analyzer.analyze(image) if image is not None else []
            if not faces:
                print(f"  no face in {image_path}")
                continue
            largest = max(faces, key=lambda f: f.box[2] * f.box[3])
            memory.add_face_embedding(person_id, largest.embedding)
            added += 1
        print(f"{name}: {added} embeddings added")

    memory.close()


if __name__ == "__main__":
    main()
