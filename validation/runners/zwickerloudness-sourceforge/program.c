/* LISQM's program for zwickerloudness (see validation/README.md): the two tools of the project in one file,
 *
 *     lisqm-zwickerloudness bandsplitter SOUND.wav SPEAKER.csv
 *     lisqm-zwickerloudness zwicker LEVELS.csv
 *
 * with the arguments and the questions of the tools themselves. zwicker prints the loudness with two decimals; the last
 * line, which is LISQM's, gives every digit of the variable N in which the tool keeps it. */
#include <stdio.h>
#include <string.h>

int bandsplitter_main(int argc, char *argv[]);
int zwicker_main(int argc, char *argv[]);
extern double N;

int main(int argc, char *argv[])
{
    if (argc == 4 && strcmp(argv[1], "bandsplitter") == 0) {
        bandsplitter_main(argc - 1, argv + 1);
    } else if (argc == 3 && strcmp(argv[1], "zwicker") == 0) {
        zwicker_main(argc - 1, argv + 1);
        printf("{\"runtime\": \"C (GCC %s)\", \"N\": %.17g}\n", __VERSION__, N);
    } else {
        fprintf(stderr, "bandsplitter SOUND.wav SPEAKER.csv, or zwicker LEVELS.csv\n");
        return 1;
    }
    return 0;
}
