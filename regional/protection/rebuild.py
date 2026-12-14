"""Rebuild the optional veto controllers for replay of the local source archive."""
from trial import ROOT,SETTINGS,compile_variant

if __name__=='__main__':
    for folder,keys in [('guardpilot',tuple(SETTINGS)),('guardrepeat',('reserve','early'))]:
        for tag in keys:
            dest=ROOT/'build/regional'/folder/'bin'/tag
            if dest.exists():raise FileExistsError('Use a fresh extraction '+str(dest))
            compile_variant(dest,tag)
