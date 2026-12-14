"""Common, path-free count of engine diagnostics by shutdown phase."""
import re

SUBSETS=('before_shutdown','shutdown','after_quit_request')


def inspect_log(path):
    log=(path/'player.log').read_text(encoding='utf8',errors='replace')
    live,marker,end=log.partition('PopsApi: Shutdown complete')
    stopping,marker2,tail=end.partition('Waiting for simulation to quit')
    if not (marker and marker2 and 'Simulation terminated' in tail):
        raise ValueError('Unrecognized shutdown sequence')
    for phase,text in zip(SUBSETS,(live,stopping,tail)):
        findings=dict(road_path_errors=text.count('Path find error:'),
                      simulation_errors=text.count('Simulation error:'),
                      tmpe_thread=text.count('at TrafficManager.Lifecycle.ThreadingExtension.'),
                      audio_null=text.count('at AudioManager.LateUpdate'),
                      exceptions=len(re.findall(r'\b\w+Exception\b',text)),
                      unknown_prefabs=text.count('Unknown prefab:'),
                      localization=text.count('was not found in the localization files'),
                      component=text.count("Can't add component"))
        yield phase,findings
