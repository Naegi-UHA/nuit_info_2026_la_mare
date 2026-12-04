import os

# Les tests ne chargent jamais le modèle de 1,7 Go.
os.environ["OCULUS_ENABLED"] = "0"
