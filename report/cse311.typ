
#pagebreak(weak: true)
#set page(margin: (x: 2.9cm, y: 1cm))

= Contributions

GitHub Insights was used to examine individual contributions and repository code frequency.

#table(
  columns: (auto, auto, auto, auto),
  inset: 5pt,
  [*Contributor*], [*Commits*], [*Additions*], [*Deletions*],
  [Ramiz], [73], [43716], [3328],
  [Esin], [17], [6667], [372],
  [Yaren], [12], [4424], [143],
  [Rana], [7], [4110], [564],
)

Yaren Sargın contributed using two GitHub accounts (sarginyaren and YarenSargin). Their contributions are combined in the table but displayed separately in the figures.

Commit counts reflect repository activity rather than individual productivity or task difficulty.

#fig("data/cse311-charts/ramiz.png", [Ramiz Özdemir’s contributions.], width: 125%)

#fig("data/cse311-charts/esin.png", [Esin Sarıaltın’s contributions.], width: 125%)

#fig("data/cse311-charts/yaren.png", [Yaren Sargın’s contributions (sarginyaren).], width: 125%)

#fig("data/cse311-charts/yaren2.png", [Yaren Sargın’s second account contributions (YarenSargin).], width: 125%)

#pagebreak(weak: true)

#fig("data/cse311-charts/rana.png", [Rana İlgi Yılmaz’s contributions.], width: 125%)

#fig("data/cse311-charts/code-frequency.png", [Weekly code additions and deletions.], width: 125%)

= Branching model

The team followed GitHub Flow.

Short-lived feature and fix branches were created from main. Changes were submitted through pull requests, reviewed by teammates and squash-merged after successful CI checks.

There were no separate long-lived development or release branches. The main branch was also the deployment branch.

The main ruleset restricted branch deletion and force pushes, required pull requests with at least one approval and conversation resolution, and required the test status check to pass.

#pagebreak(weak: true)
#set page(margin: (x: 2.2cm, y: 2.2cm))
